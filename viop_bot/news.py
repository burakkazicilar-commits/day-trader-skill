"""Adım 1 (haberler): recent headlines from RSS feeds. A feed that fails is skipped."""

import datetime as dt
import email.utils
import urllib.request
import xml.etree.ElementTree as ET

from .bars import IST


def _http_text(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def fetch_headlines(feeds, now, fetch=_http_text, hours=24, limit=60):
    seen, out = set(), []
    for url in feeds:
        try:
            root = ET.fromstring(fetch(url))
        except Exception:  # noqa: BLE001  (any broken feed is skipped)
            continue
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            if not title or title in seen:
                continue
            try:
                pub = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "")
                if pub.tzinfo is None:
                    pub = pub.replace(tzinfo=IST)
            except (TypeError, ValueError, AttributeError):
                continue
            if not (now - dt.timedelta(hours=hours) <= pub <= now + dt.timedelta(minutes=5)):
                continue
            seen.add(title)
            out.append(dict(title=title, summary=(it.findtext("description") or "").strip()[:400],
                            published=pub.isoformat(), source=url))
    out.sort(key=lambda x: x["published"], reverse=True)
    return out[:limit]
