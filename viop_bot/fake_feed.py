"""In-memory feed for tests and the --fake demo."""

from .feeds import _closed, _tf

class FakeFeed:
    name = "fake"

    def __init__(self, bars_by_key, specs, ticks=None, now_fn=None):
        self.bars, self.specs, self.ticks, self.now_fn = bars_by_key, specs, ticks or {}, now_fn

    def closed_bars(self, key, timeframe, count, now):
        return _tf(_closed(self.bars.get(key, []), now), timeframe)[-count:]

    def last_price(self, key):
        if key in self.ticks:
            return self.ticks[key]
        b = self.bars.get(key) or []
        if self.now_fn is not None:
            b = _closed(b, self.now_fn())
        return b[-1]["c"] if b else None

    def contract_spec(self, key):
        return dict(self.specs.get(key, {"multiplier": 10.0, "tick": 0.25}), source="fake")

    def resolve_symbol(self, key):
        return key
