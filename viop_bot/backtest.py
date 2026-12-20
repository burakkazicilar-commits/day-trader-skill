"""Replays the rule on past 1-hour bars. filters="tested" is the exact rule from the research
(87 trades on the fixture); filters="v1" adds the bot's H4/D1 check and its stop management."""

from .manager import next_stop
from .strategy import find_signals, htf_agrees


def backtest(bars, cfg, filters="tested", cost_rt=0.0007, carry_per_day=0.0):
    st = cfg["strategy"]
    sl, tp = float(st["stop_atr"]), float(st["target_atr"])
    trades, busy = [], -1
    for s in find_signals(bars, st):
        i, side, a = s["i"], s["side"], s["atr"]
        if i <= busy or i + 1 >= len(bars) or bars[i + 1]["t"].date() != bars[i]["t"].date():
            continue
        if filters == "v1" and not htf_agrees(bars, i, side, tuple(cfg["higher_timeframes"])):
            continue
        e = bars[i + 1]["o"]
        stop, tgt, risk = e - side * sl * a, e + side * tp * a, sl * a
        peak, px, j = 0.0, None, i + 1
        while j < len(bars):
            x = bars[j]
            if j > i + 1 and x["t"].date() != bars[j - 1]["t"].date():
                px, j = bars[j - 1]["c"], j - 1
                break
            if (x["l"] <= stop) if side > 0 else (x["h"] >= stop):
                px = min(x["o"], stop) if side > 0 else max(x["o"], stop)
                break
            if (x["h"] >= tgt) if side > 0 else (x["l"] <= tgt):
                px = (max(x["o"], tgt) if side > 0 else min(x["o"], tgt)) if j > i + 1 else tgt
                break
            if filters == "v1":   # stop moves at the bar close, effective from the next bar
                peak = max(peak, side * ((x["h"] if side > 0 else x["l"]) - e))
                stop = next_stop(side, e, stop, risk, peak, st)
            j += 1
        if px is None:
            j, px = len(bars) - 1, bars[-1]["c"]
        days = (bars[j]["t"] - bars[i + 1]["t"]).total_seconds() / 86400
        pnl = side * (px - e) / e - cost_rt - side * carry_per_day * days
        trades.append(dict(t=bars[i + 1]["t"], side=side, entry=e, exit=px, pnl_pct=pnl))
        busy = j
    n = len(trades)
    return dict(trades=trades, n=n, wins=sum(1 for t in trades if t["pnl_pct"] > 0),
                net_pct_mean=(sum(t["pnl_pct"] for t in trades) / n) if n else 0.0)
