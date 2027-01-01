"""The daily portfolio, live on paper: Turtle on Bitcoin and Ethereum, IBS on S&P 500 and Nasdaq futures.

Every tick looks at the growing day; every finished day is processed once. Days that passed while the computer was
off are replayed from the daily bars, as if the entry and stop orders had been resting in the market."""

import datetime as dt

from .analyst import make_ask
from .bars import IST
from .daily_rules import ibs, levels, new_slot, step
from .news import fetch_headlines
from .notify import send_telegram

RULE_NAMES = {"turtle": "Turtle", "ibs": "IBS"}
COMMENT_SCHEMA = {"type": "object", "properties": {"yorum": {"type": "string"}}, "required": ["yorum"],
                  "additionalProperties": False}
COMMENT_SYSTEM = """Sen Bitcoin, Ethereum, S&P 500 ve Nasdaq için kısa bir sabah notu yazan bir piyasa yorumcususun.
Sana dört piyasanın fiyatı, botun bekleyen emir seviyeleri ve son 24 saatin haber başlıkları verilecek. En fazla
4 cümlelik sade Türkçe bir yorum yaz: bugün neye dikkat etmeli, hangi haber önemli. Yalnızca verilen bilgilere dayan,
haber uydurma. Notun botun işlemlerini değiştirmez; al ya da sat tavsiyesi verme."""


def tl(x, sign=False):
    return ("%+.0f" if sign else "%.0f") % x if abs(x) < 1000 else \
        ("%s%s" % ("-" if x < 0 else "+" if sign else "", "{:,.0f}".format(abs(x)).replace(",", ".")))


def px(x):
    s = "{:,.2f}".format(x) if x < 1000 else "{:,.0f}".format(x)
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


class PortfolioEngine:
    def __init__(self, cfg, feed, state, book, ask="auto", rss_fetch=None, post=None, env=None):
        self.cfg, self.pf, self.feed, self.state, self.book = cfg, cfg["portfolio"], feed, state, book
        self.ask = (make_ask(cfg) if self.pf.get("claude_comment", True) else None) if ask == "auto" else ask
        self.rss_fetch, self.post, self.env = rss_fetch, post, env
        self._desks, self._bars, self._err = {}, {}, {}

    # -- helpers -------------------------------------------------------------------------------------
    def _desk(self, desk, status, msg):
        if self._desks.get(desk) != (status, msg):
            self._desks[desk] = (status, msg)
            self.state.set_desk(desk, status, msg)

    def _j(self, now, **ev):
        self.state.append_journal(dict(ev, ts=now.isoformat(timespec="seconds")))

    def _notify(self, text):
        kw = {}
        if self.post is not None:
            kw["post"] = self.post
        if self.env is not None:
            kw["env"] = self.env
        ok = send_telegram(text, self.cfg, **kw)
        self._desk("alerts", "done" if ok else "idle", "Telegram'a gönderildi" if ok else "Telegram kapalı")

    def _slot(self, key):
        """Orders and dates from the state file; the position itself always comes from the book."""
        raw = self.state.read("slots", {}).get(key, {})
        s = new_slot()
        s["pending"] = raw.get("pending")
        for k in ("done", "skip"):
            s[k] = dt.date.fromisoformat(raw[k]) if raw.get(k) else None
        ex = [c["closed"] for c in self.book.closed if c["key"] == key]
        s["last_exit"] = dt.date.fromisoformat(ex[-1]) if ex else None
        p = self.book.positions.get(key)
        if p:
            s["pos"] = dict(side=p["side"], entry=p["entry"], stop=p["stop"],
                            opened=dt.date.fromisoformat(p["opened"]), seen=p.get("seen"))
        return s

    def _save_slot(self, key, s):
        allv = self.state.read("slots", {})
        new = dict(pending=s["pending"], done=s["done"].isoformat() if s["done"] else None,
                   skip=s["skip"].isoformat() if s["skip"] else None)
        if allv.get(key) != new:
            allv[key] = new
            self.state.write("slots", allv)

    # -- one market ----------------------------------------------------------------------------------
    def _update(self, key, now):
        inst = self.pf["instruments"][key]
        rule = self.pf["rules"][inst["rule"]]
        bars = self.feed.bars(key, now)
        if len(bars) < 40:
            raise ValueError("yeterli geçmiş veri yok (%d gün)" % len(bars))
        self._bars[key] = bars
        s = self._slot(key)
        if s["done"] is None:          # first run: no trade for anything that happened before the bot started
            fin = [b["d"] for b in bars if b["complete"]]
            s["done"] = fin[-1]
            s["skip"] = bars[-1]["d"] if not bars[-1]["complete"] else None
            self._save_slot(key, s)
        for i, b in enumerate(bars):
            if b["d"] <= s["done"]:
                continue
            for e in step(s, bars[max(0, i - 120):i], b, rule, b["complete"]):
                self._apply(key, inst, s, e, now, late=b["complete"])
            if b["complete"]:
                s["done"] = b["d"]
                self._save_slot(key, s)
        self._save_slot(key, s)

    def _apply(self, key, inst, slot, e, now, late):
        nm, when = inst["name"], e["day"].strftime("%d.%m")
        if e["type"] == "open":
            p = self.book.open(key, inst["rule"], e["side"], e["price"], e["stop"], e["day"],
                               self.pf["risk_per_trade_pct"], self.pf["max_notional_pct"], inst, e["reason"])
            if slot["pos"] and slot["pos"].get("seen") is not None:
                p["seen"] = slot["pos"]["seen"]
                self.book.save()
            side = "ALIŞ" if e["side"] > 0 else "SATIŞ"
            self._j(now, type="p_open", symbol=nm, side=e["side"], entry=e["price"], stop=e["stop"],
                    risk_tl=p["risk_tl"], size_tl=p["notional_tl"], rule=RULE_NAMES[inst["rule"]], day=when)
            self._desk("broker", "done", "%s %s @ %s" % (nm, "AL" if e["side"] > 0 else "SAT", px(e["price"])))
            self._notify("%s · %s @ %s · stop %s\nBüyüklük %s TL, stopta kayıp en fazla yaklaşık %s TL. %s: %s. "
                         "(%s, kâğıt işlem)" % (side, nm, px(e["price"]), px(e["stop"]), tl(p["notional_tl"]),
                                                tl(p["risk_tl"]), RULE_NAMES[inst["rule"]], e["reason"], when))
        elif e["type"] == "close":
            p = self.book.close(key, e["price"], e["day"], e["reason"], inst)
            self._j(now, type="p_close", symbol=nm, exit=e["price"], reason=e["reason"], net_tl=p["pnl_tl"], day=when)
            self._desk("broker", "done", "%s kapandı: %s TL" % (nm, tl(p["pnl_tl"], True)))
            self._notify("KAPANDI · %s @ %s · %s · net %s TL (%s, kâğıt işlem)" % (
                nm, px(e["price"]), e["reason"], tl(p["pnl_tl"], True), when))
        elif e["type"] == "signal":
            self._j(now, type="p_signal", symbol=nm, want=e["want"], ibs=round(e["ibs"], 2), day=when)
            if e["day"] == max(b["d"] for b in self._bars[key] if b["complete"]):
                self._notify("%s · gün, aralığının %%%d seviyesinde kapandı: sonraki açılışta %s." % (
                    nm, round(100 * e["ibs"]), "ALIŞ" if e["want"] == "entry" else "çıkış"))

    # -- texts ---------------------------------------------------------------------------------------
    def _view(self, key, now):
        inst = self.pf["instruments"][key]
        rule = self.pf["rules"][inst["rule"]]
        bars = self._bars.get(key) or []
        out = dict(key=key, name=inst["name"], rule=inst["rule"], rule_name=RULE_NAMES[inst["rule"]], pos=None,
                   price=None, levels={}, bars=[], trades=[])
        if not bars:
            return dict(out, status="Veri bekleniyor")
        fin = [b for b in bars if b["complete"]]
        price = self.feed.price(key) or bars[-1]["c"]
        s, p = self._slot(key), self.book.positions.get(key)
        out.update(price=price, ibs=ibs(fin[-1]), last_day=fin[-1]["d"].isoformat(),
                   bars=[dict(d=b["d"].isoformat(), o=b["o"], h=b["h"], l=b["l"], c=b["c"]) for b in bars[-60:]],
                   trades=[{k: c.get(k) for k in ("side", "entry", "opened", "exit", "closed", "pnl_tl")}
                           for c in self.book.closed if c["key"] == key][-10:])
        lv = levels(fin, rule) if inst["rule"] == "turtle" else {}
        if p:
            live, _, _ = self.book.value(p, price, bars[-1]["d"], inst)
            ex = p["stop"]
            if lv and dt.date.fromisoformat(p["opened"]) < bars[-1]["d"]:
                ex = max(ex, lv["exit_long"]) if p["side"] > 0 else min(ex, lv["exit_short"])
            out["pos"] = dict(side=p["side"], entry=p["entry"], stop=p["stop"], exit_level=ex, opened=p["opened"],
                              size_tl=p["notional_tl"], risk_tl=p["risk_tl"], live_tl=live, reason=p.get("reason"))
            out["levels"] = {"exit": ex}
            st = "%s pozisyonu açık, çıkış seviyesi %s" % ("Alış" if p["side"] > 0 else "Satış", px(ex))
            if s["pending"] == "exit":
                st = "Alış pozisyonu açık, sonraki açılışta kapanacak"
        elif inst["rule"] == "turtle":
            out["levels"] = dict(buy=lv["buy"], sell=lv["sell"])
            st = "%s aşılırsa AL, %s kırılırsa SAT" % (px(lv["buy"]), px(lv["sell"]))
        elif s["pending"] == "entry":
            st = "Sinyal var: sonraki açılışta ALIŞ"
        else:
            st = "Son kapanış günün %%%d seviyesinde; %%%d altına inerse alış" % (
                round(100 * out["ibs"]), round(100 * rule["entry_below"]))
        return dict(out, status=st)

    def _equity(self, views):
        return self.book.equity() + sum(v["pos"]["live_tl"] for v in views if v["pos"])

    def _stats(self):
        def grp(ps):
            return dict(trades=len(ps), wins=sum(1 for p in ps if p["pnl_tl"] > 0), net_tl=sum(p["pnl_tl"] for p in ps))
        c = self.book.closed
        return dict(all=grp(c), turtle=grp([p for p in c if p["rule"] == "turtle"]),
                    ibs=grp([p for p in c if p["rule"] == "ibs"]),
                    costs_tl=sum(p["cost_tl"] + p["carry_tl"] for p in c))

    def _morning(self, now, views):
        lines = ["SABAH RAPORU · %s" % now.strftime("%d.%m.%Y"),
                 "Hesap: %s TL · açık parça %d/%d" % (tl(self._equity(views)), len(self.book.positions), len(views))]
        for v in views:
            lines.append("%s (%s)%s: %s" % (v["name"], v["rule_name"], " " + px(v["price"]) if v["price"] else "",
                                            v["status"]))
        if self.ask:
            self._desk("news", "working", "Haberleri okuyorum")
            kw = {"fetch": self.rss_fetch} if self.rss_fetch else {}
            heads = fetch_headlines(self.cfg["news_feeds"], now, **kw)
            self._desk("news", "done", "%d başlık" % len(heads))
            self._desk("analyst", "working", "Claude sabah notunu yazıyor")
            try:
                a = self.ask(COMMENT_SYSTEM, "%s\n\nBaşlıklar:\n%s" % (
                    "\n".join(lines), "\n".join("- " + h["title"] for h in heads[:40]) or "(haber alınamadı)"),
                    COMMENT_SCHEMA)
                lines += ["", "Claude'un notu (işlemleri etkilemez):", str(a["yorum"]).strip()]
                self._desk("analyst", "done", "Sabah notu hazır")
            except Exception as e:  # noqa: BLE001  (the comment is optional; trades do not depend on it)
                self._desk("analyst", "waiting", "Claude notu alınamadı")
                self._j(now, type="error", error="Claude notu: %s: %s" % (type(e).__name__, str(e)[:160]))
        lines += ["", "Kâğıt işlem: gerçek emir gönderilmez. Yatırım tavsiyesi değildir."]
        text = "\n".join(lines)
        self.state.write("morning", {"date": now.date().isoformat(), "text": text})
        self._j(now, type="morning")
        self._notify(text)

    def _card(self, now, views):
        day, c = now.date().isoformat(), self.book.closed
        prev = self.state.read("last_card", {}).get("equity", self.book.start)
        eq, st = self._equity(views), self._stats()
        last = self.state.read("last_card", {}).get("date", "")
        new = [p for p in c if last < p["closed"] <= day or p["closed"] == day]
        lines = ["GÜN SONU KARTI · %s (kâğıt işlem)" % now.strftime("%d.%m.%Y"),
                 "Hesap: %s TL (son karta göre %s TL, başlangıçtan beri %s TL)" % (
                     tl(eq), tl(eq - prev, True), tl(eq - self.book.start, True))]
        for p in new:
            lines.append("Kapandı: %s %s, %s, net %s TL" % (self.pf["instruments"][p["key"]]["name"],
                         "alış" if p["side"] > 0 else "satış", p["close_reason"], tl(p["pnl_tl"], True)))
        for v in views:
            if v["pos"]:
                lines.append("Açık: %s %s @ %s, şu an %s TL" % (v["name"], "alış" if v["pos"]["side"] > 0 else "satış",
                             px(v["pos"]["entry"]), tl(v["pos"]["live_tl"], True)))
        if not new and not self.book.positions:
            lines.append("Bugün işlem yok, emirler bekliyor.")
        lines.append("Test günü %d/%d · kapanan %d işlem, %d kazanan, net %s TL" % (
            self._test_day(now), self.pf["target_days"], st["all"]["trades"], st["all"]["wins"],
            tl(st["all"]["net_tl"], True)))
        text = "\n".join(lines)
        self.state.write("last_card", {"date": day, "equity": eq, "text": text})
        curve = [x for x in self.state.read("curve", []) if x[0] != day] + [[day, round(eq)]]
        self.state.write("curve", curve)
        self._j(now, type="p_card", equity=eq)
        self._desk("timemachine", "done", "Kart hazır: %s TL" % tl(eq))
        self._notify(text)

    def _test_day(self, now):
        t = self.state.read("test", {})
        if not t.get("start"):
            t = {"start": now.date().isoformat()}
            self.state.write("test", t)
        return (now.date() - dt.date.fromisoformat(t["start"])).days + 1

    # -- the loop ------------------------------------------------------------------------------------
    def safe_tick(self, now):
        try:
            self.tick(now)
        except Exception as e:  # noqa: BLE001
            try:
                self._j(now, type="error", error="%s: %s" % (type(e).__name__, e))
            except Exception:  # noqa: BLE001
                pass

    def tick(self, now):
        now = now.astimezone(IST)
        self._test_day(now)
        bad = []
        for key in self.pf["instruments"]:
            try:
                self._update(key, now)
                self._err.pop(key, None)
            except Exception as e:  # noqa: BLE001  (one market without data never stops the others)
                bad.append(self.pf["instruments"][key]["name"])
                if key not in self._err or (now - self._err[key]).total_seconds() >= 3600:
                    self._err[key] = now
                    self._j(now, type="feed_error", symbol=bad[-1], error="%s: %s" % (type(e).__name__, str(e)[:160]))
        views = [self._view(k, now) for k in self.pf["instruments"]]
        if len(bad) < len(views):      # with no data at all, wait for the next round
            hm = now.strftime("%H:%M")
            if hm >= self.pf["morning_time"] and self.state.read("morning", {}).get("date") != now.date().isoformat():
                self._morning(now, views)
            if hm >= self.pf["card_time"] and self.state.read("last_card", {}).get("date") != now.date().isoformat():
                self._card(now, views)
        self._publish(now, views, bad)

    def _publish(self, now, views, bad):
        pos = [v for v in views if v["pos"]]
        risk = sum(v["pos"]["risk_tl"] for v in pos)
        self._desk("scanner", "waiting" if bad else "done",
                   ("Veri yok: " + ", ".join(bad)) if bad else "%d piyasa güncel" % len(views))
        self._desk("calendar", "done", "Son gün: %s" % max([v.get("last_day", "") for v in views] or [""])[5:])
        sig = [v["name"] for v in views if "Sinyal var" in v["status"]]
        self._desk("entry", "working" if sig else "waiting", ("Açılışta alış: " + ", ".join(sig)) if sig else
                   "Emirler bekliyor" if len(pos) < len(views) else "Dört parça da dolu")
        self._desk("exit", "working" if pos else "idle", "%d pozisyonun stopu takipte" % len(pos) if pos else "Pozisyon yok")
        self._desk("budget", "done", "İşlem başı en fazla %s TL" % tl(self.book.equity() * self.pf["risk_per_trade_pct"] / 100))
        self._desk("risk", "working" if pos else "done", "Açık risk %s TL" % tl(risk))
        eq = self._equity(views)
        self.state.write("portfolio", dict(
            now=now.isoformat(timespec="minutes"), equity=eq, start=self.book.start, realized=self.book.equity(),
            open_risk_tl=risk, day=self._test_day(now), target_days=self.pf["target_days"], instruments=views,
            stats=self._stats(), curve=self.state.read("curve", []) + [[now.date().isoformat(), round(eq)]],
            card=self.state.read("last_card", {}).get("text", ""),
            closed=[dict(name=self.pf["instruments"].get(p["key"], {}).get("name", p["key"]), side=p["side"],
                         closed=p["closed"], reason=p["close_reason"], pnl_tl=p["pnl_tl"])
                    for p in self.book.closed[-12:]][::-1]))
        self.state.write("mode", {"feed": getattr(self.feed, "name", "?"), "execution": "paper", "kind": "portfolio",
                                  "now": now.isoformat(timespec="minutes")})
