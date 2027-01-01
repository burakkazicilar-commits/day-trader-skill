"""JSON state under trader/state/: what the bot is doing, for the office page and for restarts."""

import datetime as dt
import json
import os
import time

from .bars import IST

SECRET_WORDS = ("key", "token", "password", "secret")
DESKS = ("scanner", "news", "calendar", "analyst", "entry", "exit", "timemachine", "budget", "risk", "broker",
         "alerts")


def _clean(obj):
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items() if not any(w in k.lower() for w in SECRET_WORDS)}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


class State:
    def __init__(self, path):
        self.dir = path
        os.makedirs(path, exist_ok=True)

    def _p(self, name):
        return os.path.join(self.dir, name if "." in name else name + ".json")

    def write(self, name, obj):
        tmp = self._p(name) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1, default=str)
        for attempt in range(10):
            try:
                os.replace(tmp, self._p(name))
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.05 * (attempt + 1))

    def read(self, name, default):
        try:
            with open(self._p(name), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return default

    def append_journal(self, event):
        ev = _clean(dict(event))
        ev.setdefault("ts", dt.datetime.now(IST).isoformat(timespec="seconds"))
        with open(self._p("journal.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")

    def journal_tail(self, n=30):
        try:
            with open(self._p("journal.jsonl"), encoding="utf-8") as fh:
                lines = fh.readlines()[-n:]
        except OSError:
            return []
        out = []
        for ln in lines:
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
        return out

    def set_desk(self, desk, status, message=""):
        d = self.read("desks", {})
        d[desk] = {"status": status, "message": message, "at": dt.datetime.now(IST).isoformat(timespec="seconds")}
        self.write("desks", d)

    def office_snapshot(self):
        from .scorekeeper import hit_rate
        return {
            "updated": dt.datetime.now(IST).isoformat(timespec="seconds"),
            "desks": self.read("desks", {}),
            "report": self.read("morning", {}).get("text", ""),
            "bias": self.read("morning", {}).get("bias", {}),
            "positions": self.read("positions", []),
            "day_card": self.read("day_card", {}),
            "hit_rate": hit_rate(self),
            "journal": self.journal_tail(30),
            "mode": self.read("mode", {}),
            "chart": self.read("chart", {}),
            "test": self.read("test_summary", {}),
            "board": self.read("board", {}),
            "appetite": self.read("appetite", {}),
            "day_split": self.read("day_split", {}),
            "portfolio": self.read("portfolio", {}),
        }
