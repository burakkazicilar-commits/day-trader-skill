"""Adım 1 (takvim): the day's scheduled events plus VİOP expiry days."""

import datetime as dt
import json
import os

from .bars import IST
from .feeds import parse_contract_expiry

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "calendar_2027.json")


def _is_even_month_expiry(day):
    if day.month % 2:
        return False
    return parse_contract_expiry("X%02d%02d" % (day.month, day.year % 100)) == day


def events_for(day, path=DEFAULT_PATH):
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for e in data.get("events", []):
            if e["date"] == day.isoformat():
                h, m = map(int, e["time"].split(":"))
                out.append(dict(time=dt.datetime(day.year, day.month, day.day, h, m, tzinfo=IST), name=e["name"],
                                importance=e.get("importance", "medium")))
    if _is_even_month_expiry(day):
        out.append(dict(time=dt.datetime(day.year, day.month, day.day, 17, 30, tzinfo=IST),
                        name="VİOP vade sonu (endeks/döviz/altın)", importance="medium"))
    return sorted(out, key=lambda e: e["time"])
