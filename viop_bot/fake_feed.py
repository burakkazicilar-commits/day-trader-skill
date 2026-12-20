"""In-memory feed for tests and the --fake demo."""

import datetime as dt

from .feeds import _closed, _tf

class FakeFeed:
    name = "fake"

    def __init__(self, bars_by_key, specs, ticks=None, now_fn=None, price_bars=None, price_minutes=5):
        self.bars, self.specs, self.ticks, self.now_fn = bars_by_key, specs, ticks or {}, now_fn
        self.price_bars, self.price_minutes = price_bars or {}, price_minutes

    def closed_bars(self, key, timeframe, count, now):
        return _tf(_closed(self.bars.get(key, []), now), timeframe)[-count:]

    def last_price(self, key):
        if key in self.ticks:
            return self.ticks[key]
        if key in self.price_bars and self.now_fn is not None:   # e.g. 5-minute bars: price moves inside the hour
            now = self.now_fn()
            done = [x for x in self.price_bars[key] if x["t"] + dt.timedelta(minutes=self.price_minutes) <= now]
            if done and done[-1]["t"].date() == now.date():
                return done[-1]["c"]
        b = self.bars.get(key) or []
        if self.now_fn is not None:
            b = _closed(b, self.now_fn())
        return b[-1]["c"] if b else None

    def contract_spec(self, key):
        return dict(self.specs.get(key, {"multiplier": 10.0, "tick": 0.25}), source="fake")

    def resolve_symbol(self, key):
        return key
