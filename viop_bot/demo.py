"""--fake: replays the last recorded XU030 day from bundled data, with a stand-in for Claude that follows the
daily trend. Lets the user see the office page and the day card without MT5, internet or an API key."""

import gzip
import json
import os
import types

from .bars import load_yahoo_chart
from .fake_feed import FakeFeed

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "demo_xu030_1h.json.gz")
DATA_5M = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "demo_xu030_5m.json.gz")


def demo_bars():
    with gzip.open(DATA, "rt", encoding="utf-8") as fh:
        return load_yahoo_chart(json.load(fh))


def demo_feed(now_fn):
    b = demo_bars()
    spec = {"multiplier": 10.0, "tick": 0.25}
    with gzip.open(DATA_5M, "rt", encoding="utf-8") as fh:
        m5 = load_yahoo_chart(json.load(fh))
    return FakeFeed({"XU030": b}, {"XU030": spec}, now_fn=now_fn, price_bars={"XU030": m5}, price_minutes=5)


def demo_client():
    """Answers like the analyst would, from the context it is given: direction = daily trend, confidence 70."""

    def create(**kw):
        text = kw["messages"][0]["content"]
        ctx = json.loads(text.split("Piyasa durumu (JSON):\n", 1)[1].split("\n\nBugünün takvimi", 1)[0])
        out = {"summary": "Demo modu: yön, günlük trende göre verildi (Claude çağrılmadı)."}
        for k in ("XU030", "GOLD", "USD"):
            tr = (ctx.get(k) or {}).get("daily_trend")
            d = "up" if tr == 1 else "down" if tr == -1 else "neutral"
            out[k] = {"direction": d, "confidence": 70 if d != "neutral" else 0,
                      "reasons": ["Demo: günlük Süper Trend %s" % ("yukarı" if tr == 1 else "aşağı")] if tr else [],
                      "risk_times": []}
        return types.SimpleNamespace(stop_reason="end_turn", model="demo",
                                     content=[types.SimpleNamespace(type="text", text=json.dumps(out))])

    return types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))


def demo_board_ask(system, text, schema):
    """The board in demo mode, without Claude: bull and bear vote by the signal's side, the risk desk says yes when
    both higher timeframes agree."""
    info = json.loads(text.split("\n", 1)[1])
    up = info["sinyal"] == "alış"
    htf = all((info.get("ust_zaman_dilimleri") or {}).values())
    return {"bull": {"vote": "evet" if up else "hayır", "reason": "Demo: sinyal %s" % info["sinyal"]},
            "bear": {"vote": "hayır" if up else "evet", "reason": "Demo: sinyal %s" % info["sinyal"]},
            "risk": {"vote": "evet" if htf else "hayır",
                     "reason": "Demo: üst zaman dilimleri %s" % ("aynı yönde" if htf else "farklı yönde")},
            "summary": "Demo modu: kurul Claude'suz, basit kurallarla oy verdi."}
