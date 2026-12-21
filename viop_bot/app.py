"""Double-click entry point for the Windows app (VIOP-Botu.exe).

No arguments: no questions; the bot starts and the office page opens in the browser, where the Claude key and
Telegram can be entered. With arguments (Demo.bat, Kontrol.bat): passed to the normal command line."""

import os
import sys
import threading
import time
import webbrowser

from .main import _utf8_console, main as bot_main
from .setup import apply_setup, ensure_config  # noqa: F401  (re-exported for tests and callers)

URL = "http://127.0.0.1:8765"


def _open_later(url, delay=2.5):
    threading.Thread(target=lambda: (time.sleep(delay), webbrowser.open(url)), daemon=True).start()


def _base_dir():
    return os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd()


def run_app(argv=None, main_fn=bot_main, base_dir=None, open_browser=_open_later, input_fn=None, env=None):
    _utf8_console()
    env = os.environ if env is None else env
    argv = list(sys.argv[1:] if argv is None else argv)
    base_dir = base_dir or _base_dir()
    os.chdir(base_dir)
    if not argv and env.get("VIOP_SMOKE"):   # build check: start like a double-click, one round, then exit
        ensure_config(base_dir)
        print("VİOP Botu çalışıyor (açılış testi).")
        return main_fn(["--office", "--once"])
    if argv:
        if "--office" in argv and open_browser:
            open_browser(URL)
        return main_fn(argv)
    ensure_config(base_dir)
    print("VİOP Botu çalışıyor (kâğıt işlem, gerçek emir yok).")
    print("Ofis ekranı tarayıcıda açılıyor: %s" % URL)
    print("Açılmazsa bu adresi tarayıcına yaz. Botu kapatmak için bu pencereyi kapat.\n")
    if open_browser:
        open_browser(URL)
    return main_fn(["--office"])


def entry(run=run_app, base_dir=None, input_fn=input, out=print):
    """What the .exe runs. An error never closes the window silently: it is shown and written to trader/hata.log."""
    import traceback
    base_dir = base_dir or _base_dir()
    try:
        rc = run(base_dir=base_dir)
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:  # noqa: BLE001
        text = traceback.format_exc()
        os.makedirs(os.path.join(base_dir, "trader"), exist_ok=True)
        log = os.path.join(base_dir, "trader", "hata.log")
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + text + "\n")
        out("\nBir hata oluştu ve bot durdu:\n" + text)
        out("Bu yazı şu dosyaya da kaydedildi: %s" % log)
        out("Bu dosyanın içeriğini (ya da bu pencerenin ekran görüntüsünü) Claude'a gönderebilirsin.")
        rc = 1
    if rc:
        try:
            input_fn("\nKapatmak için Enter'a bas...")
        except EOFError:
            pass
    return rc


if __name__ == "__main__":
    sys.exit(entry())
