"""python -m viop_bot  [--config trader/config.json] [--feed mt5|yahoo] [--office] [--check] [--once] [--fake]"""

import argparse
import datetime as dt
import os
import sys
import time

from .bars import IST
from .config import load_config, validate
from .engine import Engine
from .paper import PaperLedger
from .state import State


class _Clock:
    def __init__(self, t=None):
        self.t = t

    def __call__(self):
        return self.t or dt.datetime.now(IST)


def _feed(args, cfg, clock):
    if args.fake:
        from .demo import demo_feed
        return demo_feed(clock)
    from .feeds import FeedUnavailable, MT5Feed, YahooFeed
    if (args.feed or cfg["price_source"]) == "mt5":
        try:
            return MT5Feed(cfg)
        except FeedUnavailable as e:
            print("MT5 kullanılamıyor (%s). Yahoo gecikmeli spot veriyle devam ediliyor." % e)
    return YahooFeed(cfg)


def check_claude(cfg):
    backend = cfg["analyst"].get("backend", "claude_code")
    print("Sabah analizi:", {"claude_code": "Claude Code (üyeliğin)", "api": "Claude API (ücretli)",
                             "none": "Claude'suz (günlük trend)"}.get(backend, backend))
    if backend == "claude_code":
        from .analyst import find_claude
        import subprocess
        p = find_claude(cfg)
        if not p:
            print("  Claude Code bulunamadı. Kurmak için PowerShell'de: irm https://claude.ai/install.ps1 | iex")
            print("  Sonra yeni bir pencerede: claude   ve açılan ekranda /login ile üyeliğinle giriş yap.")
        else:
            env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
            try:
                r = subprocess.run([p, "auth", "status", "--text"], capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=30, env=env)
                print("  Claude Code: %s\n  %s" % (p, (r.stdout or r.stderr).strip().replace("\n", "\n  ")))
            except Exception as e:  # noqa: BLE001
                print("  Claude Code çalıştırılamadı: %s" % e)
    elif backend == "api":
        print("  API anahtarı:", "var" if os.environ.get("ANTHROPIC_API_KEY") else "yok")


def check(cfg, feed):
    print("Ayar kontrolü:", "tamam" if not validate(cfg) else "; ".join(validate(cfg)))
    print("Fiyat kaynağı:", feed.name, "| yürütme:", cfg["execution"], "(gerçek emir gönderilmez)")
    if hasattr(feed, "is_demo"):
        print("MT5 hesabı:", "DEMO" if feed.is_demo() else "GERÇEK (bot yine de emir göndermez)")
    for key in cfg["contracts"]:
        try:
            print("  %-5s sembol=%s  sözleşme=%s" % (key, feed.resolve_symbol(key), feed.contract_spec(key)))
            now = dt.datetime.now(IST)
            last = feed.closed_bars(key, "H1", 1, now)
            hint = "; bir saatlik fark varsa mt5.server_utc_offset_hours ayarını düzeltin" if feed.name == "mt5" else ""
            print("        son kapanmış saatlik mum: %s (şimdi %s)%s"
                  % (last[-1]["t"].strftime("%d.%m %H:%M") if last else "yok", now.strftime("%H:%M"), hint))
        except Exception as e:  # noqa: BLE001
            print("  %-5s HATA: %s" % (key, e))
    check_claude(cfg)
    print("Telegram:", "açık" if cfg["telegram"].get("enabled") and os.environ.get("TELEGRAM_BOT_TOKEN") else "kapalı")
    return 0


def _utf8_console():
    """Windows consoles default to a code page without Turkish letters; print UTF-8 instead of crashing."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        except Exception:  # noqa: BLE001
            pass


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(prog="viop_bot", description="VİOP günlük analiz ve kâğıt işlem botu")
    ap.add_argument("--config", help="ayar dosyası (varsayılan: trader/config.json varsa o)")
    ap.add_argument("--mode", choices=["portfolio", "viop"],
                    help="portfolio: Turtle + IBS, günlük (varsayılan); viop: XU030 1 saatlik bot")
    ap.add_argument("--feed", choices=["mt5", "yahoo"])
    ap.add_argument("--state", help="durum klasörü (varsayılan: ayardaki state_dir)")
    ap.add_argument("--office", action="store_true", help="ofis ekranını http://127.0.0.1:8765 adresinde aç")
    ap.add_argument("--check", action="store_true", help="bağlantıları ve sözleşmeleri kontrol et, çık")
    ap.add_argument("--once", action="store_true", help="tek tur çalış, çık")
    ap.add_argument("--fake", action="store_true", help="demo: kayıtlı son günü tekrar oynat (internet/MT5 gerekmez)")
    ap.add_argument("--speed", type=float, default=None,
                    help="--fake: piyasada her 5 dakikalık adım için beklenen saniye (varsayılan 2: bir gün yaklaşık 4 dk)")
    ap.add_argument("--day", help="--fake: tekrar oynatılacak gün (YYYY-AA-GG); varsayılan kayıttaki son gün")
    args = ap.parse_args(argv)

    path = args.config or ("trader/config.json" if os.path.exists("trader/config.json") else None)
    cfg = load_config(path)
    problems = validate(cfg)
    if problems:
        print("Ayar hataları:\n- " + "\n- ".join(problems))
        return 2
    if (args.mode or cfg["mode"]) == "portfolio":
        from .daily_main import run
        return run(args, cfg, path)
    clock = _Clock()
    feed = _feed(args, cfg, clock)
    if args.check:
        return check(cfg, feed)

    state_dir = args.state or cfg["state_dir"]
    if args.fake and not args.state:
        state_dir = os.path.join(state_dir, "demo")
    state = State(state_dir)
    ledger = PaperLedger(os.path.join(state_dir, "ledger.json"), cfg["paper"])
    shadow = PaperLedger(os.path.join(state_dir, "shadow.json"), cfg["paper"])
    client = None
    if args.fake:
        from .demo import demo_client
        client = demo_client()
        cfg["telegram"]["enabled"] = False
    offline = {}
    if args.fake:
        def _offline(*a, **k):
            raise OSError("demo modu: internet kullanılmaz")
        offline = {"fetch": _offline, "rss_fetch": _offline}
    if args.fake:
        from .demo import demo_board_ask
        offline["board_ask"] = demo_board_ask
    engine = Engine(cfg, feed, state, ledger, analyst_client=client, shadow=shadow, **offline)
    server = None
    if args.office:
        from .server import serve
        from .setup import apply_setup, ensure_config, setup_status
        cfg_file = path or (None if args.fake else ensure_config(os.getcwd()))

        def _setup(data):
            res = apply_setup(data, cfg_file)
            if res["telegram"]:
                cfg["telegram"]["enabled"] = True
        server = serve(state, port=cfg["office"]["port"], setup_fn=_setup, setup_status=lambda: setup_status(cfg))
        print("Ofis ekranı: http://127.0.0.1:%d" % cfg["office"]["port"])

    try:
        if args.fake:
            last = (dt.date.fromisoformat(args.day) if args.day else feed.bars["XU030"][-1]["t"].date())
            t = dt.datetime(last.year, last.month, last.day, 8, 50, tzinfo=IST)
            speed = 2.0 if args.speed is None else args.speed
            while t.hour < 19:
                clock.t = t
                engine.safe_tick(t)
                t += dt.timedelta(minutes=5)
                if speed:
                    time.sleep(speed)
            print(state.read("last_card", {}).get("text", ""))
            if server and not args.once:
                print("Demo bitti. Ofis ekranı açık; kapatmak için Ctrl+C.")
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


if __name__ == "__main__":
    sys.exit(main())
