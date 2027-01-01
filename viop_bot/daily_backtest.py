"""Replays past daily bars through the live bot's own step() and Book."""

from .daily_book import Book
from .daily_rules import new_slot, step

WARMUP = 60


def backtest(data, pf, start=None, risk_pct=None):
    """data: {key: [bars]}. Returns the book and the daily account value [(date, tl)]."""
    book = Book(None, pf["start_equity_tl"])
    slots = {k: new_slot() for k in data}
    idx = {k: {b["d"]: i for i, b in enumerate(v)} for k, v in data.items()}
    last, curve = {}, []
    risk = pf["risk_per_trade_pct"] if risk_pct is None else risk_pct
    for d in sorted({b["d"] for v in data.values() for b in v}):
        if start and d < start:
            continue
        for k, bars in data.items():
            i = idx[k].get(d)
            if i is None or i < WARMUP:
                continue
            inst = pf["instruments"][k]
            for e in step(slots[k], bars[max(0, i - 120):i], bars[i], pf["rules"][inst["rule"]], True):
                if e["type"] == "open":
                    book.open(k, inst["rule"], e["side"], e["price"], e["stop"], d, risk, pf["max_notional_pct"], inst,
                              e["reason"])
                elif e["type"] == "close":
                    book.close(k, e["price"], d, e["reason"], inst)
            last[k] = bars[i]["c"]
        curve.append((d, book.equity() + sum(book.value(p, last[k], d, pf["instruments"][k])[0]
                                             for k, p in book.positions.items())))
    return book, curve
