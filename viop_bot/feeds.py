"""Where prices come from. Every feed hands out CLOSED bars only (a bar is closed one hour after it starts).

MT5Feed: live VİOP futures prices from the broker's MetaTrader 5 terminal (Windows). No orders are sent.
YahooFeed: delayed spot proxies (XU030.IS, gram gold from GC=F x USDTRY=X, USDTRY=X); contract specs from config."""

import calendar
import datetime as dt
import json
import os
import time
import urllib.request

from .bars import IST, load_yahoo_chart, to_daily, to_h4


class FeedUnavailable(Exception):
    pass


def parse_contract_expiry(code):
    """F_XU0301226 -> last business day of 12/2026 (holidays ignored)."""
    mm, yy = int(code[-4:-2]), 2000 + int(code[-2:])
    d = dt.date(yy, mm, calendar.monthrange(yy, mm)[1])
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


def pick_contract(codes, today, roll_days):
    """Nearest expiry still more than `roll_days` calendar days away."""
    live = [c for c in codes if today < parse_contract_expiry(c) - dt.timedelta(days=roll_days)]
    if not live:
        raise FeedUnavailable("uygun vade bulunamadı: %s" % ", ".join(codes))
    return min(live, key=parse_contract_expiry)


def _closed(bars, now, hours=1):
    return [b for b in bars if b["t"] + dt.timedelta(hours=hours) <= now]


def _tf(bars, timeframe):
    return bars if timeframe == "H1" else (to_h4(bars) if timeframe == "H4" else to_daily(bars))


def _http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


class YahooFeed:
    name = "yahoo"
    BASE = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=60d&interval=1h"

    def __init__(self, cfg, fetch=_http_json, ttl=60):
        self.cfg, self.fetch, self.ttl = cfg, fetch, ttl
        self._cache = {}

    def _chart(self, ticker, drop_before_hour=0):
        hit = self._cache.get(ticker)
        if hit and time.time() - hit[0] < self.ttl:
            return hit[1]
        bars = load_yahoo_chart(self.fetch(self.BASE % ticker), drop_before_hour)
        self._cache[ticker] = (time.time(), bars)
        return bars

    def _h1(self, key):
        y = self.cfg["contracts"][key]["yahoo"]
        if key == "XU030":
            return self._chart(y, 10)
        session = lambda b: [x for x in b if x["t"].weekday() < 5 and 10 <= x["t"].hour <= 17]  # noqa: E731
        if y == "GRAM_GOLD":
            g = {x["t"]: x for x in self._chart("GC=F")}
            u = {x["t"]: x for x in self._chart("USDTRY=X")}
            out = []
            for t in sorted(set(g) & set(u)):
                f = lambda k: g[t][k] * u[t][k] / 31.1035  # noqa: E731
                out.append(dict(t=t, o=f("o"), h=max(f("h"), f("o"), f("c")), l=min(f("l"), f("o"), f("c")), c=f("c")))
            return session(out)
        return session(self._chart(y))

    def closed_bars(self, key, timeframe, count, now):
        """Yahoo's index data runs ~15 minutes late: a bar counts as closed only once that delay has passed."""
        delay = dt.timedelta(minutes=self.cfg.get("yahoo_delay_minutes", 15))
        return _tf(_closed(self._h1(key), now - delay), timeframe)[-count:]

    def last_price(self, key):
        b = self._h1(key)
        return b[-1]["c"] if b else None

    def contract_spec(self, key):
        return dict(self.cfg["contract_specs"][key], source="config")

    def resolve_symbol(self, key):
        return self.cfg["contracts"][key]["yahoo"]


class MT5Feed:
    """Reads prices and contract specs from a running MetaTrader 5 terminal. Credentials come from the
    environment (MT5_LOGIN, MT5_PASSWORD, MT5_SERVER); without them the logged-in terminal is used."""

    name = "mt5"

    def __init__(self, cfg):
        try:
            import MetaTrader5 as mt5
        except ImportError as e:
            raise FeedUnavailable("MetaTrader5 paketi yüklenemedi (%s)" % e)
        off = cfg.get("mt5", {}).get("server_utc_offset_hours", 3)
        self.mt5, self.cfg, self.off = mt5, cfg, dt.timedelta(hours=off)
        kw = {}
        if os.environ.get("MT5_LOGIN"):
            kw = dict(login=int(os.environ["MT5_LOGIN"]), password=os.environ.get("MT5_PASSWORD", ""),
                      server=os.environ.get("MT5_SERVER", ""))
        if not mt5.initialize(**kw):
            raise FeedUnavailable("MT5'e bağlanılamadı (%s). MetaTrader 5 programı açık ve demo hesabına giriş"
                                  " yapılmış olmalı" % (mt5.last_error(),))
        self._sym = {}

    def is_demo(self):
        info = self.mt5.account_info()
        return bool(info) and info.trade_mode == self.mt5.ACCOUNT_TRADE_MODE_DEMO

    def resolve_symbol(self, key, today=None):
        today = today or dt.datetime.now(IST).date()
        prefix = self.cfg["contracts"][key]["mt5_prefix"]
        codes = [s.name for s in (self.mt5.symbols_get(group=prefix + "*") or []) if s.name[-4:].isdigit()]
        sym = pick_contract(codes, today, self.cfg["roll_days_before_expiry"])
        self.mt5.symbol_select(sym, True)
        self._sym[(key, today)] = sym
        return sym

    def symbol_for(self, key, today=None):
        """The contract to use today; resolved again every day so the bot rolls before expiry."""
        today = today or dt.datetime.now(IST).date()
        return self._sym.get((key, today)) or self.resolve_symbol(key, today)

    def _rates(self, key, count, today=None):
        sym = self.symbol_for(key, today)
        rates = self.mt5.copy_rates_from_pos(sym, self.mt5.TIMEFRAME_H1, 0, count + 1)
        out = []
        for r in rates if rates is not None else []:
            t = (dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(seconds=int(r["time"])) - self.off)
            t = t.astimezone(IST)
            if t.weekday() >= 5 or not 10 <= t.hour <= 17:   # day session only, like the tested rule
                continue
            out.append(dict(t=t, o=float(r["open"]), h=float(r["high"]), l=float(r["low"]), c=float(r["close"])))
        return out

    def closed_bars(self, key, timeframe, count, now):
        n = 3 * count * (1 if timeframe == "H1" else 4 if timeframe == "H4" else 9)
        return _tf(_closed(self._rates(key, n, now.date()), now), timeframe)[-count:]

    def last_price(self, key):
        sym = self.symbol_for(key)
        tick = self.mt5.symbol_info_tick(sym)
        return float(tick.last or tick.bid) if tick else None

    def contract_spec(self, key):
        sym = self.symbol_for(key)
        info = self.mt5.symbol_info(sym)
        if info is None:
            raise FeedUnavailable("%s için sözleşme bilgisi alınamadı" % sym)
        return dict(multiplier=float(info.trade_contract_size), tick=float(info.trade_tick_size), source="mt5",
                    symbol=sym)
