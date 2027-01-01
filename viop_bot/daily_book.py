"""Kâğıt defter for the daily portfolio. Position size comes from the stop: the loss at the stop, costs included, is
risk_pct of the account. Profit is the price change in percent applied to the position's TL size (the USD/TRY move
of the margin is left out)."""

import datetime as dt
import json
import os
import time


def _d(x):
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(x[:10])


class Book:
    def __init__(self, path, start_equity_tl):
        self.path, self.start = path, float(start_equity_tl)
        self.positions, self.closed = {}, []
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
            self.positions, self.closed = raw.get("positions", {}), raw.get("closed", [])
            self.start = raw.get("start", self.start)

    def save(self):
        if not self.path:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(dict(start=self.start, positions=self.positions, closed=self.closed), fh, ensure_ascii=False,
                      indent=1)
        for attempt in range(10):
            try:
                return os.replace(tmp, self.path)
            except PermissionError:      # Windows: the office page or a virus scanner has it open for a moment
                if attempt == 9:
                    raise
                time.sleep(0.05 * (attempt + 1))

    def equity(self):
        return self.start + sum(p["pnl_tl"] for p in self.closed)

    def open(self, key, rule, side, price, stop, day, risk_pct, max_notional_pct, inst, reason=""):
        cost = 2 * inst["cost_per_side_pct"] / 100.0
        eq = self.equity()
        dist = abs(price - stop) / price + cost
        risk = eq * risk_pct / 100.0
        notional = min(risk / dist, eq * max_notional_pct / 100.0)
        p = dict(key=key, rule=rule, side=side, entry=price, stop=stop, opened=_d(day).isoformat(), reason=reason,
                 notional_tl=notional, risk_tl=notional * dist)
        self.positions[key] = p
        self.save()
        return p

    def value(self, p, price, day, inst):
        """(net, costs, carry) in TL if the position were closed at this price."""
        days = max(0, (_d(day) - _d(p["opened"])).days)
        carry = p["notional_tl"] * inst["carry_long_pct"] / 100.0 * days / 365.0 if p["side"] > 0 else 0.0
        cost = p["notional_tl"] * 2 * inst["cost_per_side_pct"] / 100.0
        return p["side"] * (price / p["entry"] - 1) * p["notional_tl"] - cost - carry, cost, carry

    def close(self, key, price, day, reason, inst):
        p = self.positions.pop(key)
        net, cost, carry = self.value(p, price, day, inst)
        p.update(exit=price, closed=_d(day).isoformat(), close_reason=reason, pnl_tl=net, cost_tl=cost, carry_tl=carry)
        self.closed.append(p)
        self.save()
        return p
