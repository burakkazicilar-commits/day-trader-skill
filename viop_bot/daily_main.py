"""Command line of the daily portfolio (mode "portfolio"): run, --check, --fake demo."""

import datetime as dt
import gzip
import json
import os
import time

from .bars import IST
from .daily_book import Book
from .daily_engine import RULE_NAMES, PortfolioEngine, px, tl
from .daily_feed import YahooDaily
from .daily_rules import ibs, levels
from .state import State

PKG = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(PKG, "office", "portfolio.html")
DEMO_DAYS = 120


class DemoFeed:
    """Recorded daily bars; each day grows in four steps: open, first extreme, second extreme, close."""
    name = "fake"

    def __init__(self, path=os.path.join(PKG, "data", "demo_daily.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.rows = {k: [dict(d=dt.date.fromisoformat(r[0]), o=r[1], h=r[2], l=r[3], c=r[4]) for r in v]
                     for k, v in raw.items()}
        self._price = {}

    def days(self):
        return sorted({b["d"] for v in self.rows.values() for b in v})

    def price(self, key):
        return self._price.get(key)

    def bars(self, key, now):
        today, part = now.date(), now.hour // 6
        out = []
        for b in self.rows[key]:
            if b["d"] < today:
                out.append(dict(b, complete=True))
            elif b["d"] == today:
                path = [b["o"], b["l"], b["h"], b["c"]] if b["c"] > b["o"] else [b["o"], b["h"], b["l"], b["c"]]
                seen = path[:part + 1]
                out.append(dict(d=today, o=b["o"], h=max(seen), l=min(seen), c=seen[-1], complete=False))
        self._price[key] = out[-1]["c"] if out else None
        return out


def check(cfg):
    from .main import check_claude
    pf, now = cfg["portfolio"], dt.datetime.now(IST)
    feed = YahooDaily(pf["instruments"])
    print("Ayar kontrolü: tamam · kâğıt işlem (gerçek emir gönderilmez)")
    print("Hesap: %s TL, %d parça, işlem başı en fazla %%%s risk" % (tl(pf["start_equity_tl"]), len(pf["instruments"]),
                                                                   str(pf["risk_per_trade_pct"]).replace(".", ",")))
    for k, i in pf["instruments"].items():
        try:
            fin = [b for b in feed.bars(k, now) if b["complete"]]
            if i["rule"] == "turtle":
                lv = levels(fin, pf["rules"]["turtle"])
                what = "%s aşılırsa AL, %s kırılırsa SAT" % (px(lv["buy"]), px(lv["sell"]))
            else:
                what = "son kapanış günün %%%d seviyesinde" % round(100 * ibs(fin[-1]))
            print("  %-9s (%s) fiyat %s · %s · son gün %s" % (i["name"], RULE_NAMES[i["rule"]], px(feed.price(k)), what,
                                                            fin[-1]["d"].strftime("%d.%m")))
        except Exception as e:  # noqa: BLE001
            print("  %-9s HATA: %s: %s" % (i["name"], type(e).__name__, e))
    check_claude(cfg)
    print("Telegram:", "açık" if cfg["telegram"].get("enabled") and os.environ.get("TELEGRAM_BOT_TOKEN") else "kapalı")
    return 0


def run(args, cfg, path):
    if args.check:
        return check(cfg)
    state_dir = os.path.join(args.state or cfg["state_dir"], "portfoy-demo" if args.fake else "portfoy")
    if args.fake:
        for f in ("book.json", "slots.json", "journal.jsonl", "last_card.json", "morning.json", "curve.json", "test.json"):
            if os.path.exists(os.path.join(state_dir, f)):
                os.remove(os.path.join(state_dir, f))      # the demo always starts from day one
        cfg["telegram"]["enabled"] = False
    state = State(state_dir)
    book = Book(os.path.join(state_dir, "book.json"), cfg["portfolio"]["start_equity_tl"])
    feed = DemoFeed() if args.fake else YahooDaily(cfg["portfolio"]["instruments"])
    engine = PortfolioEngine(cfg, feed, state, book, **({"ask": None} if args.fake else {}))
    server = None
    if args.office:
        from .server import serve
        from .setup import apply_setup, ensure_config, setup_status
        cfg_file = path or (None if args.fake else ensure_config(os.getcwd()))

        def _setup(data):
            if apply_setup(data, cfg_file)["telegram"]:
                cfg["telegram"]["enabled"] = True
        server = serve(state, port=cfg["office"]["port"], setup_fn=_setup, setup_status=lambda: setup_status(cfg),
                       page=PAGE)
        print("Ofis ekranı: http://127.0.0.1:%d" % cfg["office"]["port"])
    try:
        if args.fake:
            speed = 0.4 if args.speed is None else args.speed
            for d in feed.days()[-DEMO_DAYS:]:
                for h in (1, 7, 13, 19):
                    engine.safe_tick(dt.datetime(d.year, d.month, d.day, h, 30, tzinfo=IST))
                    if speed:
                        time.sleep(speed)
            print(state.read("last_card", {}).get("text", ""))
            if server and not args.once:
                print("Demo bitti. Ofis ekranı açık; kapatmak için bu pencereyi kapat.")
                while True:
                    time.sleep(1)
            return 0
        while True:
            engine.safe_tick(dt.datetime.now(IST))
            if args.once:
                return 0
            time.sleep(cfg["loop_seconds"])
    except KeyboardInterrupt:
        print("Durduruldu.")
        return 0
    finally:
        if server:
            server.shutdown()
