"""The Time Machine desk now keeps score: was this morning's direction right by the close?"""

from .bars import to_daily


def record_forecast(state, date, bias):
    f = state.read("forecasts", {})
    f[date.isoformat()] = {k: v["direction"] for k, v in bias.items()}
    state.write("forecasts", f)


def evaluate_day(state, date, feed, now):
    """Actual direction per contract = sign of today's close vs the previous day's close."""
    f = state.read("forecasts", {})
    day = f.get(date.isoformat())
    if not day:
        return {}
    actual = {}
    for key in day:
        try:
            days = to_daily(feed.closed_bars(key, "H1", 40, now))
        except Exception:  # noqa: BLE001
            continue
        today = [d for d in days if d["t"].date() == date]
        before = [d for d in days if d["t"].date() < date]
        if today and before:
            ch = today[-1]["c"] - before[-1]["c"]
            actual[key] = "up" if ch > 0 else "down" if ch < 0 else "flat"
    res = state.read("results", {})
    res[date.isoformat()] = {"forecast": day, "actual": actual}
    state.write("results", res)
    return res[date.isoformat()]


def hit_rate(state):
    out = {}
    for day in state.read("results", {}).values():
        for k, fc in day["forecast"].items():
            act = day["actual"].get(k)
            if fc == "neutral" or act is None:
                continue
            r = out.setdefault(k, {"hits": 0, "total": 0})
            r["total"] += 1
            r["hits"] += int(fc == act)
    for r in out.values():
        r["rate"] = r["hits"] / r["total"] if r["total"] else None
    return out
