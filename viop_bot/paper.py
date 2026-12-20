"""Kâğıt işlem defteri: no real orders. Fills with slippage and approximate VİOP fees, end-of-day card."""

import datetime as dt
import json
import os


def _iso(t):
    return t.isoformat()


def _dt(s):
    return dt.datetime.fromisoformat(s)


class PaperLedger:
    def __init__(self, path, cfg_paper):
        self.path, self.cfg = path, cfg_paper
        self.positions = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.positions = json.load(fh).get("positions", [])

    # -- money ---------------------------------------------------------------------------------------
    def fees_tl(self, notional_tl):
        """One side: broker commission + exchange fee + BSMV on the commission."""
        com = notional_tl * self.cfg["commission_per_side_pct"] / 100.0
        exch = notional_tl * self.cfg["exchange_fee_pct"] / 100.0
        return com + exch + com * self.cfg["bsmv_pct_of_commission"] / 100.0

    def _slip(self, spec):
        return self.cfg.get("slippage_ticks", 1) * spec["tick"]

    # -- trades --------------------------------------------------------------------------------------
    def open(self, symbol, side, qty, price, stop, target, spec, t, reason):
        entry = price + side * self._slip(spec)
        pos = dict(id="%s-%s" % (symbol, t.strftime("%Y%m%d%H%M")), symbol=symbol, side=side, qty=qty,
                   entry=entry, stop=stop, initial_stop=stop, target=target, spec=spec, opened=_iso(t),
                   reason=reason, peak_fav=0.0, status="open")
        self.positions.append(pos)
        self.save()
        return pos

    def _get(self, pos_id):
        for p in self.positions:
            if p["id"] == pos_id:
                return p
        raise KeyError(pos_id)

    def update_stop(self, pos_id, new_stop):
        p = self._get(pos_id)
        p["stop"] = new_stop
        self.save()

    def set_field(self, pos_id, **fields):
        self._get(pos_id).update(fields)
        self.save()

    def note_peak(self, pos_id, peak_fav):
        p = self._get(pos_id)
        p["peak_fav"] = max(p.get("peak_fav", 0.0), peak_fav)
        self.save()

    def check_bar(self, pos_id, bar):
        """Close on stop or target touched by this bar. Stop first if both; a gap through the stop fills at
        the bar's open."""
        p = self._get(pos_id)
        s = p["side"]
        if (bar["l"] <= p["stop"]) if s > 0 else (bar["h"] >= p["stop"]):
            px = min(bar["o"], p["stop"]) if s > 0 else max(bar["o"], p["stop"])
            return self.close(pos_id, px, bar["t"], "stop")
        if p["target"] is not None and ((bar["h"] >= p["target"]) if s > 0 else (bar["l"] <= p["target"])):
            return self.close(pos_id, p["target"], bar["t"], "hedef")
        return None

    def close(self, pos_id, price, t, reason):
        p = self._get(pos_id)
        s, spec, q = p["side"], p["spec"], p["qty"]
        exit_px = price - s * self._slip(spec)
        gross = s * (exit_px - p["entry"]) * spec["multiplier"] * q
        fees = self.fees_tl(p["entry"] * spec["multiplier"] * q) + self.fees_tl(exit_px * spec["multiplier"] * q)
        p.update(exit=exit_px, closed=_iso(t), close_reason=reason, gross_tl=gross, fees_tl=fees,
                 net_tl=gross - fees, status="closed")
        self.save()
        return dict(p, reason=reason)

    def open_positions(self):
        return [p for p in self.positions if p["status"] == "open"]

    def closed(self):
        return [p for p in self.positions if p["status"] == "closed"]

    # -- the card ------------------------------------------------------------------------------------
    def day_card(self, date):
        day = [p for p in self.closed() if _dt(p["closed"]).date() == date]
        eq = pk = dd = 0.0
        for p in sorted(day, key=lambda p: p["closed"]):
            eq += p["net_tl"]
            pk = max(pk, eq)
            dd = max(dd, pk - eq)
        cum = sum(p["net_tl"] for p in self.closed())
        return dict(date=date.isoformat(), trades=len(day), wins=sum(1 for p in day if p["net_tl"] > 0),
                    gross_tl=sum(p["gross_tl"] for p in day), commission_tl=sum(p["fees_tl"] for p in day),
                    net_tl=sum(p["net_tl"] for p in day), cum_net_tl=cum,
                    equity_tl=self.cfg["start_equity_tl"] + cum, max_dd_tl=dd,
                    source=sorted({p["spec"].get("source", "?") for p in day}))

    def save(self):
        d = os.path.dirname(self.path)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"positions": self.positions}, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
