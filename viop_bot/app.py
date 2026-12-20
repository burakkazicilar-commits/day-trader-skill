"""Double-click entry point for the Windows app (VIOP-Botu.exe).

With no arguments: first-run questions (once), then the bot with the office page, opened in the browser.
With arguments (Demo.bat, Kontrol.bat): passed straight to the normal command line."""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

from .main import main as bot_main

PKG = os.path.dirname(os.path.abspath(__file__))


def _setx(name, value):
    """Store a value in the Windows user environment (not in any file of the bot)."""
    if os.name == "nt":
        subprocess.run(["setx", name, value], capture_output=True, check=False)


def first_run_setup(base_dir, input_fn=input, env=None, save_env=_setx, out=print):
    env = os.environ if env is None else env
    tdir = os.path.join(base_dir, "trader")
    os.makedirs(tdir, exist_ok=True)
    marker = os.path.join(tdir, ".kurulum_tamam")
    cfg_path = os.path.join(tdir, "config.json")
    if not os.path.exists(cfg_path):
        shutil.copyfile(os.path.join(PKG, "config.example.json"), cfg_path)
    if os.path.exists(marker):
        return
    out("\n=== VİOP Botu: ilk kurulum (bir kez sorulur) ===\n")
    if not env.get("ANTHROPIC_API_KEY"):
        out("Sabah analizini Claude yapar. Claude Console'dan aldığın API anahtarını yapıştır.")
        out("(Boş bırakırsan bot çalışır ama sabah yönü 'nötr' kalır ve işlem açmaz. Sonra eklemek için")
        out(" trader klasöründeki .kurulum_tamam dosyasını silip uygulamayı yeniden aç.)")
        key = input_fn("Claude API anahtarı: ").strip()
        if key:
            env["ANTHROPIC_API_KEY"] = key
            if save_env:
                save_env("ANTHROPIC_API_KEY", key)
            out("Anahtar Windows kullanıcı ayarlarına kaydedildi (bot dosyalarına yazılmadı).")
    ans = input_fn("Telegram'dan bildirim almak ister misin? (e/h): ").strip().lower()
    if ans.startswith("e"):
        token = input_fn("Telegram bot belirteci (@BotFather verir): ").strip()
        chat = input_fn("Telegram sohbet numaran (@userinfobot gösterir): ").strip()
        if token and chat:
            env["TELEGRAM_BOT_TOKEN"], env["TELEGRAM_CHAT_ID"] = token, chat
            if save_env:
                save_env("TELEGRAM_BOT_TOKEN", token)
                save_env("TELEGRAM_CHAT_ID", chat)
            with open(cfg_path, encoding="utf-8") as fh:
                cfg = json.load(fh)
            cfg.setdefault("telegram", {})["enabled"] = True
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, ensure_ascii=False, indent=2)
    with open(marker, "w", encoding="utf-8") as fh:
        fh.write("tamam\n")
    out("\nAyarlar: %s (komisyon oranı, risk sınırları burada)\n" % cfg_path)


def _open_later(url, delay=2.5):
    threading.Thread(target=lambda: (time.sleep(delay), webbrowser.open(url)), daemon=True).start()


def run_app(argv=None, main_fn=bot_main, base_dir=None, open_browser=_open_later):
    from .main import _utf8_console
    _utf8_console()
    argv = list(sys.argv[1:] if argv is None else argv)
    base_dir = base_dir or (os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd())
    os.chdir(base_dir)
    if argv:
        if "--office" in argv and open_browser:
            open_browser("http://127.0.0.1:8765")
        return main_fn(argv)
    first_run_setup(base_dir)
    print("VİOP Botu çalışıyor (kâğıt işlem, gerçek emir yok). Ofis ekranı tarayıcıda açılıyor:")
    print("http://127.0.0.1:8765   Kapatmak için bu pencereyi kapat.\n")
    if open_browser:
        open_browser("http://127.0.0.1:8765")
    return main_fn(["--office"])


if __name__ == "__main__":
    sys.exit(run_app())
