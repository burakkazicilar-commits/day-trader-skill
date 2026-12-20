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


def run_app(argv=None, main_fn=bot_main, base_dir=None, open_browser=_open_later, input_fn=None):
    _utf8_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    base_dir = base_dir or (os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd())
    os.chdir(base_dir)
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


if __name__ == "__main__":
    sys.exit(run_app())
