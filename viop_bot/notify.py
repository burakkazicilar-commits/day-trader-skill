"""Telegram messages (optional). Token and chat id come only from the environment."""

import json
import os
import urllib.parse
import urllib.request


def _post(url, data):
    body = urllib.parse.urlencode(data).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=15) as r:
        return json.loads(r.read().decode()).get("ok", False)


def send_telegram(text, cfg, post=_post, env=None):
    env = os.environ if env is None else env
    if not cfg.get("telegram", {}).get("enabled"):
        return False
    token, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    try:
        return bool(post("https://api.telegram.org/bot%s/sendMessage" % token, {"chat_id": chat, "text": text[:4000]}))
    except Exception:  # noqa: BLE001  (a failed message never stops the bot)
        return False
