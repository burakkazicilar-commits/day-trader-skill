"""Settings the user enters on the office page (no console questions): Claude key and Telegram.
Keys go to the Windows user environment and this process's environment, never into the bot's files."""

import json
import os
import shutil
import subprocess

PKG = os.path.dirname(os.path.abspath(__file__))


def save_user_env(name, value):
    if os.name == "nt":
        subprocess.run(["setx", name, value], capture_output=True, check=False)


def ensure_config(base_dir):
    tdir = os.path.join(base_dir, "trader")
    os.makedirs(tdir, exist_ok=True)
    path = os.path.join(tdir, "config.json")
    if not os.path.exists(path):
        shutil.copyfile(os.path.join(PKG, "config.example.json"), path)
    return path


def apply_setup(data, cfg_path, env=None, save_env=save_user_env):
    env = os.environ if env is None else env
    key = (data.get("anthropic_key") or "").strip()
    if key:
        env["ANTHROPIC_API_KEY"] = key
        if save_env:
            save_env("ANTHROPIC_API_KEY", key)
    token, chat = (data.get("telegram_token") or "").strip(), (data.get("telegram_chat") or "").strip()
    if token and chat:
        env["TELEGRAM_BOT_TOKEN"], env["TELEGRAM_CHAT_ID"] = token, chat
        if save_env:
            save_env("TELEGRAM_BOT_TOKEN", token)
            save_env("TELEGRAM_CHAT_ID", chat)
        if cfg_path:
            with open(cfg_path, encoding="utf-8-sig") as fh:
                cfg = json.load(fh)
            cfg.setdefault("telegram", {})["enabled"] = True
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, ensure_ascii=False, indent=2)
    return {"claude": bool(key), "telegram": bool(token and chat)}


def setup_status(cfg, env=None):
    from .analyst import find_claude
    env = os.environ if env is None else env
    backend = cfg.get("analyst", {}).get("backend", "claude_code")
    return {"backend": backend, "claude_code": bool(find_claude(cfg)),
            "claude": bool(find_claude(cfg)) if backend == "claude_code" else
            bool(env.get("ANTHROPIC_API_KEY")) if backend == "api" else True,
            "telegram": bool(cfg.get("telegram", {}).get("enabled") and env.get("TELEGRAM_BOT_TOKEN")
                             and env.get("TELEGRAM_CHAT_ID"))}
