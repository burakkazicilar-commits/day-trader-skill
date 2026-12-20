"""One trading day, tick by tick: sabah raporu -> tarama -> pozisyon yönetimi -> seans sonu -> gün sonu kartı.
Every step is idempotent, so the bot can be restarted at any time of day."""

import datetime as dt

from .analyst import analyze
from .bias import final_bias, render_morning_report
from .calendar import events_for
from .context import market_context
from .manager import next_stop, should_flatten
from .news import fetch_headlines
from .notify import send_telegram
from .risk import check_entry, size_contracts
from .scorekeeper import evaluate_day, hit_rate, record_forecast
from .strategy import find_signals, htf_agrees


def _at(now, hm):
    h, m = map(int, hm.split(":"))
    return now.replace(hour=h, minute=m, second=0, microsecond=0)


def _tl(x):
    return ("%+.0f TL" % x).replace(",", ".")


class Engine:
    def __init__(self, cfg, feed, state, ledger, analyst_client=None, fetch=None, rss_fetch=None, post=None,
                 env=None, calendar_path=None):
        self.cfg, self.feed, self.state, self.ledger = cfg, feed, state, ledger
        self.client, self.fetch, self.rss_fetch, self.post, self.env = analyst_client, fetch, rss_fetch, post, env
        self.calendar_path = calendar_path

    # -- helpers -------------------------------------------------------------------------------------
    def _notify(self, text):
        kw = {}
        if self.post is not None:
            kw["post"] = self.post
        if self.env is not None:
            kw["env"] = self.env
        ok = send_telegram(text, self.cfg, **kw)
        self.state.set_desk("alerts", "done" if ok else "idle", "Telegram'a gönderildi" if ok else "Telegram kapalı")

    def _day(self, now):
        d = self.state.read("day", {})
        if d.get("date") != now.date().isoformat():
            d = {"date": now.date().isoformat(), "morning": False, "evaluated": False, "seen": []}
            self.state.write("day", d)
        return d

    def _save_day(self, d):
        self.state.write("day", d)

    def _events(self, now):
        kw = {"path": self.calendar_path} if self.calendar_path else {}
        return events_for(now.date(), **kw)

    # -- the day -------------------------------------------------------------------------------------
    def _j(self, event):
        ev = dict(event)
        if getattr(self, "now", None) is not None:
            ev.setdefault("ts", self.now.isoformat(timespec="seconds"))
        self.state.append_journal(ev)

    def safe_tick(self, now):
        """tick(), but an error (network, file lock, broker data) is written to the journal and the bot goes on."""
        try:
            self.tick(now)
        except Exception as e:  # noqa: BLE001
            try:
                self._j({"type": "error", "error": "%s: %s" % (type(e).__name__, e)})
            except Exception:  # noqa: BLE001
                pass

    def tick(self, now):
        self.now = now
        if now.weekday() >= 5:
            self.publish(now)
            return
        s = self.cfg["session"]
        d = self._day(now)
        if not d["morning"] and now >= _at(now, s["morning_report"]):
            self.morning(now)
            d["morning"] = True
            self._save_day(d)
        if now >= _at(now, s["first_entry"]).replace(hour=9, minute=30):
            self.manage(now)
            if now < _at(now, s["flat_by"]):
                self.scan(now)
        if not d["evaluated"] and now >= _at(now, s["evaluate"]):
            self.evaluate(now)
            d = self._day(now)
            d["evaluated"] = True
            self._save_day(d)
        self.publish(now)

    def morning(self, now):
        st = self.state
        for desk, msg in (("calendar", "Takvime bakıyorum"), ("news", "Haberleri okuyorum"),
                          ("scanner", "Dünkü kapanış ve trendler")):
            st.set_desk(desk, "working", msg)
        kw = {"fetch": self.fetch} if self.fetch else {}
        ctx = market_context(self.feed, now, self.cfg, **kw)
        st.set_desk("scanner", "done", "Piyasa durumu hazır")
        events = self._events(now)
        st.set_desk("calendar", "done", "%d olay" % len(events))
        rkw = {"fetch": self.rss_fetch} if self.rss_fetch else {}
        heads = fetch_headlines(self.cfg["news_feeds"], now, **rkw)
        st.set_desk("news", "done", "%d başlık" % len(heads))
        st.set_desk("analyst", "working", "Sabah analizi (Claude)")
        analysis = analyze(ctx, events, heads, self.cfg, client=self.client)
        bias = final_bias(analysis, ctx, self.cfg)
        text = render_morning_report(bias, analysis, events, now.date(), self.cfg)
        st.set_desk("analyst", "done" if analysis["_meta"]["ok"] else "waiting",
                    "Rapor hazır" if analysis["_meta"]["ok"] else "Analiz alınamadı: işlem yok")
        st.write("morning", {"date": now.date().isoformat(), "text": text, "bias": bias,
                             "events": [dict(e, time=e["time"].isoformat()) for e in events],
                             "meta": analysis["_meta"], "context": ctx})
        record_forecast(st, now.date(), bias)
        if not st.read("test", {}).get("start"):
            st.write("test", {"start": now.date().isoformat()})
        self._j({"type": "morning", "bias": bias, "ok": analysis["_meta"]["ok"]})
        self._notify(text)

    def _bias(self, now, key):
        m = self.state.read("morning", {})
        if m.get("date") != now.date().isoformat():
            return {"direction": "neutral", "confidence": 0}
        return m.get("bias", {}).get(key, {"direction": "neutral", "confidence": 0})

    def scan(self, now):
        d = self._day(now)
        st_cfg = self.cfg["strategy"]
        for key, c in self.cfg["contracts"].items():
            try:
                bars = self.feed.closed_bars(key, "H1", 300, now)
            except Exception as e:  # noqa: BLE001
                self._j({"type": "feed_error", "symbol": key, "error": str(e)})
                continue
            if len(bars) < 30 or bars[-1]["t"].date() != now.date():
                continue
            i = len(bars) - 1
            seen = "%s@%s" % (key, bars[i]["t"].isoformat())
            if seen in d["seen"]:
                continue
            d["seen"].append(seen)
            self._save_day(d)
            self.state.set_desk("entry", "working", "%s mumu kapandı, kural kontrolü" % key)
            sig = [s for s in find_signals(bars, st_cfg) if s["i"] == i]
            if not sig:
                self.state.set_desk("entry", "idle", "%s: sinyal yok" % key)
                continue
            s = sig[0]
            side = s["side"]
            if not c.get("trade"):
                self._j({"type": "shadow_signal", "symbol": key, "side": side,
                                           "bar": bars[i]["t"].isoformat(), "note": "gölge: işlem yok"})
                self.state.set_desk("entry", "done", "%s gölge sinyal kaydedildi" % key)
                continue
            htf = htf_agrees(bars, i, side, tuple(self.cfg["higher_timeframes"]))
            price = self.feed.last_price(key)
            spec = self.feed.contract_spec(key)
            stop_pts = st_cfg["stop_atr"] * s["atr"]
            qty = size_contracts(self.cfg["risk"]["risk_per_trade_tl"], stop_pts, spec["multiplier"],
                                 self.cfg["risk"]["max_contracts"])
            today = [p for p in self.ledger.positions if p["opened"][:10] == now.date().isoformat()]
            closed_net = sum(p.get("net_tl", 0.0) for p in today if p["status"] == "closed")
            ctx = dict(symbol=key, side=side, now=now, bias=self._bias(now, key), htf_ok=htf,
                       day_card={"trades": len(today), "net_tl": closed_net},
                       open_positions=self.ledger.open_positions(), events=[e["time"] for e in self._events(now)],
                       contracts=qty, trade_enabled=True)
            self.state.set_desk("risk", "working", "Kontrol")
            ok, why = check_entry(ctx, self.cfg)
            self.state.set_desk("risk", "done" if ok else "waiting", why)
            self._j({"type": "signal", "symbol": key, "side": side, "bar": bars[i]["t"].isoformat(),
                                       "verdict": "GEÇER" if ok else "ENGELLE", "why": why})
            if not ok or price is None:
                continue
            self.state.set_desk("budget", "done", "%d kontrat" % qty)
            stop = price - side * stop_pts
            target = price + side * st_cfg["target_atr"] * s["atr"]
            p = self.ledger.open(key, side, qty, price, stop, target, spec, now,
                                 "Süper Trend + dalgayı yutan mum (%s)" % bars[i]["t"].strftime("%H:%M"))
            self.ledger.set_field(p["id"], initial_risk=abs(p["entry"] - stop), last_bar=bars[i]["t"].isoformat())
            self.state.set_desk("broker", "done", "Kâğıt defter: %s %s @ %.2f" % ("AL" if side > 0 else "SAT", key,
                                                                               p["entry"]))
            self._j({"type": "open", "symbol": key, "side": side, "qty": qty, "entry": p["entry"],
                                       "stop": stop, "target": target})
            self._notify("%s %s %d kontrat @ %.2f · stop %.2f · hedef %.2f (kâğıt işlem)" % (
                "ALIŞ" if side > 0 else "SATIŞ", key, qty, p["entry"], stop, target))

    def _closed_note(self, c):
        self._j({"type": "close", "symbol": c["symbol"], "reason": c["close_reason"],
                                   "exit": c["exit"], "net_tl": c["net_tl"]})
        self.state.set_desk("exit", "done", "%s kapandı (%s): %s" % (c["symbol"], c["close_reason"], _tl(c["net_tl"])))
        self._notify("%s pozisyonu kapandı (%s) · net %s" % (c["symbol"], c["close_reason"], _tl(c["net_tl"])))

    def manage(self, now):
        st_cfg = self.cfg["strategy"]
        for p in list(self.ledger.open_positions()):
            key, side = p["symbol"], p["side"]
            opened = dt.datetime.fromisoformat(p["opened"])
            if opened.date() < now.date():   # the bot was down at flat_by: never carry a position overnight
                px = self.feed.last_price(key)
                self._closed_note(self.ledger.close(p["id"], px if px is not None else p["entry"], now,
                                                    "önceki günden kalan"))
                continue
            self.state.set_desk("exit", "working", "%s stop/hedef takibi" % key)
            try:
                bars = self.feed.closed_bars(key, "H1", 50, now)
            except Exception:  # noqa: BLE001
                bars = []
            last = p.get("last_bar")
            closed = None
            for b in bars:
                if b["t"] + dt.timedelta(hours=1) <= opened or (last and b["t"].isoformat() <= last):
                    continue
                closed = self.ledger.check_bar(p["id"], b)
                self.ledger.set_field(p["id"], last_bar=b["t"].isoformat())
                if closed:
                    break
                fav = side * ((b["h"] if side > 0 else b["l"]) - p["entry"])
                self.ledger.note_peak(p["id"], max(0.0, fav))
                cur = self.ledger._get(p["id"])
                ns = next_stop(side, cur["entry"], cur["stop"], cur.get("initial_risk") or abs(cur["entry"] -
                               cur["initial_stop"]), cur["peak_fav"], st_cfg)
                if ns != cur["stop"]:
                    self.ledger.update_stop(p["id"], ns)
                    self._j({"type": "stop_moved", "symbol": key, "stop": ns})
            if closed:
                self._closed_note(closed)
                continue
            price = self.feed.last_price(key)
            cur = self.ledger._get(p["id"])
            if price is not None and ((price <= cur["stop"]) if side > 0 else (price >= cur["stop"])):
                fill = min(price, cur["stop"]) if side > 0 else max(price, cur["stop"])   # a gap fills at the price
                self._closed_note(self.ledger.close(p["id"], fill, now, "stop"))
            elif price is not None and should_flatten(now, self.cfg["session"]):
                self._closed_note(self.ledger.close(p["id"], price, now, "seans sonu"))

    def test_summary(self, now):
        """The running paper test: every trading day since the first morning report."""
        t = self.state.read("test", {})
        if not t.get("start"):
            t = {"start": now.date().isoformat()}
            self.state.write("test", t)
        start = t["start"]
        days = sorted(d for d in self.state.read("results", {}) if d >= start)
        closed = sorted((p for p in self.ledger.closed() if p["closed"][:10] >= start), key=lambda p: p["closed"])
        nets = [p["net_tl"] for p in closed]
        wins, losses = [x for x in nets if x > 0], [-x for x in nets if x <= 0]
        eq = pk = dd = 0.0
        for x in nets:
            eq += x
            pk = max(pk, eq)
            dd = max(dd, pk - eq)
        hits = total = 0
        for d, r in self.state.read("results", {}).items():
            if d < start:
                continue
            for k, fc in r["forecast"].items():
                act = r["actual"].get(k)
                if fc != "neutral" and act is not None:
                    total += 1
                    hits += int(fc == act)
        s = dict(start=start, days=len(days), target_days=int(self.cfg.get("test_days", 10)), trades=len(nets),
                 wins=len(wins), win_rate=(len(wins) / len(nets)) if nets else None, net_tl=sum(nets),
                 avg_win_tl=(sum(wins) / len(wins)) if wins else None,
                 avg_loss_tl=(sum(losses) / len(losses)) if losses else None,
                 fees_tl=sum(p["fees_tl"] for p in closed), max_dd_tl=dd, direction_hits=hits, direction_total=total)
        self.state.write("test_summary", s)
        return s

    def evaluate(self, now):
        self.state.set_desk("timemachine", "working", "Sabah tahmini ile kapanış karşılaştırılıyor")
        res = evaluate_day(self.state, now.date(), self.feed, now)
        card = self.ledger.day_card(now.date())
        hr = hit_rate(self.state)
        lines = ["GÜN SONU KARTI · %s (kâğıt işlem)" % now.strftime("%d.%m.%Y"),
                 "İşlem: %d (kazanan %d)" % (card["trades"], card["wins"]),
                 "Brüt: %s · Komisyon: -%.0f TL · Net: %s" % (_tl(card["gross_tl"]), card["commission_tl"],
                                                             _tl(card["net_tl"])),
                 "Toplam net: %s · Kâğıt hesap: %.0f TL · Günün en büyük düşüşü: %.0f TL" % (
                     _tl(card["cum_net_tl"]), card["equity_tl"], card["max_dd_tl"])]
        for k, v in (res or {}).get("forecast", {}).items():
            lines.append("%s tahmini: %s · gerçekleşen: %s" % (k, v, res.get("actual", {}).get(k, "?")))
        for k, r in hr.items():
            if r["total"]:
                lines.append("%s yön isabeti: %d/%d" % (k, r["hits"], r["total"]))
        if not self.state.read("test", {}).get("start"):
            self.state.write("test", {"start": now.date().isoformat()})
        ts = self.test_summary(now)
        lines.append("Test günü %d/%d · testte toplam %d işlem, net %s" % (ts["days"], ts["target_days"], ts["trades"],
                                                                         _tl(ts["net_tl"])))
        if ts["days"] == ts["target_days"]:
            lines += ["", "2 HAFTALIK TEST TAMAMLANDI (%s başlangıçlı, kâğıt işlem)" % ts["start"],
                      "İşlem: %d · kazanan: %d%s" % (ts["trades"], ts["wins"],
                                                    " (%%%d)" % round(100 * ts["win_rate"]) if ts["win_rate"] is not None else ""),
                      "Net: %s · komisyon: -%.0f TL · en büyük düşüş: %.0f TL" % (_tl(ts["net_tl"]), ts["fees_tl"],
                                                                               ts["max_dd_tl"]),
                      "Ortalama kazanç: %s · ortalama kayıp: %s" % (
                          _tl(ts["avg_win_tl"]) if ts["avg_win_tl"] is not None else "-",
                          ("-%.0f TL" % ts["avg_loss_tl"]) if ts["avg_loss_tl"] is not None else "-"),
                      "Sabah yön isabeti: %d/%d" % (ts["direction_hits"], ts["direction_total"]),
                      "Not: birkaç işlem, bir sistemin işe yaradığını kanıtlamaya yetmez."]
        if "config" in card.get("source", []):
            lines.append("Not: gecikmeli spot veri ve ayardaki sözleşme bilgileriyle hesaplandı.")
        text = "Gün sonu\n" + "\n".join(lines)
        self.state.write("day_card", card)
        self.state.write("last_card", {"text": text, "card": card})
        self._j({"type": "day_card", "card": card})
        self.state.set_desk("timemachine", "done", "Kart hazır: %s" % _tl(card["net_tl"]))
        self._notify(text)

    def publish(self, now):
        pos = []
        for p in self.ledger.open_positions():
            price = self.feed.last_price(p["symbol"])
            live = (p["side"] * (price - p["entry"]) * p["spec"]["multiplier"] * p["qty"]) if price else None
            pos.append(dict(symbol=p["symbol"], side=p["side"], qty=p["qty"], entry=p["entry"], stop=p["stop"],
                            target=p["target"], price=price, live_tl=live, opened=p["opened"]))
        self.state.write("positions", pos)
        chart = {"now": now.isoformat(timespec="minutes")}
        for key, c in self.cfg["contracts"].items():
            if not c.get("trade"):
                continue
            try:
                bars = [b for b in self.feed.closed_bars(key, "H1", 12, now) if b["t"].date() == now.date()]
                price = self.feed.last_price(key)
            except Exception:  # noqa: BLE001
                continue
            trades = []
            for p in self.ledger.positions:
                if p["symbol"] != key or p["opened"][:10] != now.date().isoformat():
                    continue
                t = dict(side=p["side"], entry=p["entry"], opened=p["opened"], stop=p["stop"], target=p["target"])
                if p["status"] == "closed":
                    t.update(exit=p["exit"], closed=p["closed"], reason=p.get("close_reason"), net_tl=p.get("net_tl"))
                trades.append(t)
            chart[key] = {"bars": [dict(t=b["t"].isoformat(), o=b["o"], h=b["h"], l=b["l"], c=b["c"]) for b in bars],
                          "price": price, "trades": trades}
        self.state.write("chart", chart)
        self.state.write("day_card", self.ledger.day_card(now.date()))
        self.state.write("mode", {"feed": getattr(self.feed, "name", "?"), "execution": self.cfg["execution"],
                                  "now": now.isoformat(timespec="minutes")})
