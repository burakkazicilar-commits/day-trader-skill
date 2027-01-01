"""Daily bars and last prices for the portfolio (Yahoo: BTC-USD, ETH-USD, ES=F, NQ=F).

A trading day is the UTC day for crypto and 18:00-17:00 New York time for the CME index futures."""

import datetime as dt

from .feeds import _http_json

UTC = dt.timezone.utc
BASE = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s"


def _ny(t):
    """New York time without a time zone database (Windows has none): US summer time rule since 2007."""
    u = t.astimezone(UTC)
    mar, nov = dt.date(u.year, 3, 8), dt.date(u.year, 11, 1)
    a = mar + dt.timedelta(days=(6 - mar.weekday()) % 7)
    b = nov + dt.timedelta(days=(6 - nov.weekday()) % 7)
    summer = dt.datetime(a.year, a.month, a.day, 7, tzinfo=UTC) <= u < dt.datetime(b.year, b.month, b.day, 6, tzinfo=UTC)
    return u + dt.timedelta(hours=-4 if summer else -5)


def session_date(t, session):
    if session == "crypto":
        return t.astimezone(UTC).date()
    n = _ny(t)
    d = n.date() + dt.timedelta(days=1) if n.hour >= 18 else n.date()
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def is_complete(day, now, session):
    if session == "crypto":
        return now.astimezone(UTC) >= dt.datetime(day.year, day.month, day.day, tzinfo=UTC) + dt.timedelta(days=1, minutes=5)
    n = _ny(now)
    return n.date() > day or (n.date() == day and (n.hour, n.minute) >= (17, 15))


def is_open(now, session):
    if session == "crypto":
        return True
    n = _ny(now)
    return not (n.weekday() == 5 or (n.weekday() == 4 and n.hour >= 17) or (n.weekday() == 6 and n.hour < 18)
                or n.hour == 17)


def _rows(js):
    r = js["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    for i, t in enumerate(r.get("timestamp") or []):
        v = [q[k][i] for k in ("open", "high", "low", "close")]
        yield dt.datetime.fromtimestamp(t, UTC), (v if all(v) else None)


class YahooDaily:
    name = "yahoo"

    def __init__(self, instruments, fetch=_http_json, cache_seconds=60):
        self.inst, self.fetch, self.cache_seconds = instruments, fetch, cache_seconds
        self._cache, self._price, self._filled = {}, {}, {}

    def price(self, key):
        return self._price.get(key)

    def _from_hours(self, key, day):
        """Yahoo leaves yesterday's crypto bar empty for some hours after midnight: rebuild it from hourly bars."""
        if (key, day) not in self._filled:
            c, s = self.inst[key], None
            for t, v in _rows(self.fetch(BASE % (c["yahoo"], "5d", "1h"))):
                if v and session_date(t, c["session"]) == day:
                    s = [v[0], v[1], v[2], v[3]] if s is None else [s[0], max(s[1], v[1]), min(s[2], v[2]), v[3]]
            if s is None:
                return None
            self._filled[(key, day)] = s
        return self._filled[(key, day)]

    def bars(self, key, now):
        """Oldest first: dict(d, o, h, l, c, complete). Ends before a recent day that Yahoo has not filled yet."""
        hit = self._cache.get(key)
        if hit and (now - hit[0]).total_seconds() < self.cache_seconds:
            return hit[1]
        c = self.inst[key]
        js = self.fetch(BASE % (c["yahoo"], "1y", "1d"))
        days = {}
        for t, v in _rows(js):
            d = session_date(t, c["session"])
            if v or d not in days:
                days[d] = v
        out = []
        for d in sorted(days):
            v = days[d]
            if v is None:
                if (now.astimezone(UTC).date() - d).days > 4 or c["session"] != "crypto":
                    continue
                v = self._from_hours(key, d)
                if v is None:
                    break
            out.append(dict(d=d, o=v[0], h=max(v), l=min(v), c=v[3], complete=is_complete(d, now, c["session"])))
        self._price[key] = js["chart"]["result"][0]["meta"].get("regularMarketPrice")
        self._cache[key] = (now, out)
        return out
