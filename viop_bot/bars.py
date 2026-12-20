"""Bars: dicts with t (bar START, Europe/Istanbul), o, h, l, c. Loading and aggregation."""

import datetime as dt

IST = dt.timezone(dt.timedelta(hours=3), "Europe/Istanbul")  # Türkiye has no DST


def load_yahoo_chart(raw, drop_before_hour=10):
    """Yahoo v8 chart JSON -> bars. Bars starting before drop_before_hour are dropped: the index's
    first bar of the day opens at a stale, pre-open value that cannot be traded."""
    r = raw["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    out = []
    for k, ts in enumerate(r.get("timestamp") or []):
        o, h, l, c = q["open"][k], q["high"][k], q["low"][k], q["close"][k]
        if None in (o, h, l, c):
            continue
        t = dt.datetime.fromtimestamp(ts, IST)
        if t.hour < drop_before_hour:
            continue
        out.append(dict(t=t, o=float(o), h=float(h), l=float(l), c=float(c)))
    return out


def _group(bars, key):
    out, cur, k0 = [], None, object()
    for x in bars:
        k = key(x)
        if k != k0:
            if cur:
                out.append(cur)
            cur, k0 = dict(t=x["t"], o=x["o"], h=x["h"], l=x["l"], c=x["c"]), k
        else:
            cur["h"] = max(cur["h"], x["h"])
            cur["l"] = min(cur["l"], x["l"])
            cur["c"] = x["c"]
    if cur:
        out.append(cur)
    return out


def to_h4(bars):
    """Two 4-hour bars per session day: bars starting before 14:00, and from 14:00 on."""
    return _group(bars, lambda x: (x["t"].date(), x["t"].hour < 14))


def to_daily(bars):
    return _group(bars, lambda x: x["t"].date())
