"""The user's rule (adım 5) and the higher-timeframe check (adım 6), on CLOSED 1-hour bars.

Supertrend(10, 3) gives the trend. Against it come at least `min_wave` opposite-coloured candles, then a
candle in the trend's colour that engulfs the whole wave: it closes beyond the open of the wave's first
candle and beyond the open of the last one, and opens near the previous close."""

from .bars import to_daily, to_h4
from .indicators import atr, supertrend


def _red(x):
    return x["c"] < x["o"]


def _green(x):
    return x["c"] > x["o"]


def find_signals(bars, st_cfg):
    n, m = st_cfg["supertrend"]
    trend = supertrend(bars, int(n), float(m))
    av = atr(bars, int(st_cfg.get("atr_period", 14)))
    tol = float(st_cfg.get("open_tolerance", 0.0005))
    whole = st_cfg.get("engulf", "whole_wave") == "whole_wave"
    out = []
    for i in range(20, len(bars)):
        side = trend[i]
        if trend[i - 1] != side:
            continue
        x = bars[i]
        withc, against = (_green, _red) if side > 0 else (_red, _green)
        if not withc(x):
            continue
        run = 0
        while i - 1 - run >= 0 and against(bars[i - 1 - run]):
            run += 1
        if run < int(st_cfg.get("min_wave", 2)):
            continue
        p, first = bars[i - 1], bars[i - run]
        if side > 0:
            ok = x["c"] > p["o"] and x["o"] <= p["c"] * (1 + tol) and (not whole or x["c"] > first["o"])
        else:
            ok = x["c"] < p["o"] and x["o"] >= p["c"] * (1 - tol) and (not whole or x["c"] < first["o"])
        if ok:
            out.append(dict(i=i, side=side, atr=av[i], t=x["t"]))
    return out


def _closes_group(x, tf):
    """True when bar x is the last 1-hour bar of its H4/D1 group (known from the clock, no look-ahead)."""
    h = x["t"].hour
    if tf == "H4":
        return h == 13 or h >= 17
    return h >= 17


def _htf_series(bars_h1, tf):
    groups = to_h4(bars_h1) if tf == "H4" else to_daily(bars_h1)
    trend = supertrend(groups, 10, 3.0)
    key = (lambda x: (x["t"].date(), x["t"].hour < 14)) if tf == "H4" else (lambda x: x["t"].date())
    gi, idx, prev = -1, [], None
    for x in bars_h1:
        k = key(x)
        if k != prev:
            gi += 1
            prev = k
        idx.append(gi)
    return trend, idx


_cache = {}


def htf_agrees(bars_h1, i, side, timeframes=("H4", "D1")):
    """Every higher timeframe's last COMPLETED bar has Supertrend in `side`'s direction."""
    for tf in timeframes:
        ck = (id(bars_h1), len(bars_h1), tf)
        if ck not in _cache:
            _cache.clear() if len(_cache) > 8 else None
            _cache[ck] = _htf_series(bars_h1, tf)
        trend, idx = _cache[ck]
        g = idx[i] if _closes_group(bars_h1[i], tf) else idx[i] - 1
        if g < 0 or trend[g] != side:
            return False
    return True
