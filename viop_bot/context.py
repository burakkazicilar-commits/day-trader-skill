"""Adım 2: yesterday and the general trend per contract, plus what world markets did overnight."""

import datetime as dt

from .bars import load_yahoo_chart, to_daily, to_h4
from .feeds import _http_json
from .indicators import supertrend

OVERNIGHT = {"es_pct": "ES=F", "usdtry_pct": "USDTRY=X", "gold_pct": "GC=F"}


def _overnight(now, fetch, hours=16):
    out = {}
    for k, tic in OVERNIGHT.items():
        try:
            bars = load_yahoo_chart(fetch("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=5d&interval=1h"
                                          % tic), 0)
            bars = [b for b in bars if b["t"] + dt.timedelta(hours=1) <= now]
            ref = [b for b in bars if b["t"] <= now - dt.timedelta(hours=hours)]
            out[k] = round(100 * (bars[-1]["c"] / ref[-1]["c"] - 1), 2) if bars and ref else None
        except Exception:  # noqa: BLE001
            out[k] = None
    return out


def market_context(feed, now, cfg, fetch=_http_json, keys=None):
    keys = keys or tuple(cfg["contracts"])
    ctx = {"_overnight": _overnight(now, fetch)}
    for key in keys:
        try:
            h1 = feed.closed_bars(key, "H1", 600, now)
        except Exception as e:  # noqa: BLE001
            ctx[key] = {"error": str(e)}
            continue
        past = [b for b in h1 if b["t"].date() < now.date()]
        days = to_daily(past)
        if len(days) < 2:
            ctx[key] = {"error": "yeterli geçmiş veri yok"}
            continue
        y = days[-1]
        closes = [d["c"] for d in days]
        sma20 = sum(closes[-20:]) / min(20, len(closes))
        ctx[key] = dict(prev_day=y["t"].date().isoformat(), prev_close=y["c"],
                        prev_change_pct=round(100 * (y["c"] / days[-2]["c"] - 1), 2),
                        prev_range_pct=round(100 * (y["h"] - y["l"]) / y["c"], 2),
                        daily_trend=supertrend(days)[-1], h4_trend=supertrend(to_h4(past))[-1],
                        sma20_above=y["c"] > sma20)
    return ctx
