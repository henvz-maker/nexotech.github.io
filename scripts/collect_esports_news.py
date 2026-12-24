#!/usr/bin/env python3
"""Collect public esports headlines from Google News RSS and write a small JSON feed.

This first stage publishes headline cards with links to the original publishers.
It does not copy full articles or invent AI-written reporting.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

FEEDS = {
    "CS2": [
        '("Counter-Strike 2" OR CS2) esports',
        '("Counter-Strike 2" OR CS2) esports Brasil',
    ],
    "League of Legends": [
        '"League of Legends" esports',
        '"League of Legends" esports Brasil',
    ],
    "Valorant": [
        'Valorant esports VCT',
        'Valorant esports Brasil',
    ],
    "Dota 2": [
        '"Dota 2" esports tournament',
        '"Dota 2 esports Brasil',
    ],
    "Rainbow Six Siege": [
        '"Rainbow Six Siege" esports',
        '"Rainbow Six Siege" esports Brasil',
    ],
}
BASE = "https://news.google.com/rss/search"
OUTPUT = Path("data/esports-news.json")
MAX_AGE = timedelta(days=3)
MAX_ITEMS = 120


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def fetch_feed(query: str) -> bytes:
    params = urllib.parse.urlencode({
        "q": query,
        "hl": "pt-BR",
        "gl": "BR",
        "ceid": "BR:pt-419",
    })
    request = urllib.request.Request(
        f"{BASE}?{params}",
        headers={"User-Agent": "NEXO-TECH-NewsBot/1.0 (public RSS reader)"},
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()


def parse_date(value: str) -> datetime | None:
    try:
        dt = parsedate_to_datetime(value)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def main() -> None:
    now = datetime.now(timezone.utc)
    cutoff = now - MAX_AGE
    items: dict[str, dict] = {}
    errors: list[str] = []

    for game, queries in FEEDS.items():
        for query in queries:
            try:
                root = ET.fromstring(fetch_feed(query))
                for node in root.findall("./channel/item"):
                    title = clean(node.findtext("title"))
                    link = clean(node.findtext("link"))
                    description = clean(node.findtext("description"))
                    source_node = node.find("source")
                    source = clean(source_node.text if source_node is not None else "")
                    published = parse_date(clean(node.findtext("pubDate")))
                    if not title or not link or not published or published < cutoff:
                        continue
                    key = link.split("&", 1)[0]
                    candidate = {
                        "id": key,
                        "game": game,
                        "title": title,
                        "summary": re.sub(r"<[^>]+>", " ", description),
                        "source": source or "Google Notícias",
                        "url": link,
                        "published_at": published.isoformat(),
                    }
                    # Keep one entry per canonical link, preserving its first game match.
                    items.setdefault(key, candidate)
                time.sleep(0.4)
            except Exception as exc:  # Keep other game feeds running if one fails.
                errors.append(f"{game}: {type(exc).__name__}")

    ordered = sorted(items.values(), key=lambda x: x["published_at"], reverse=True)[:MAX_ITEMS]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": now.isoformat(),
        "count": len(ordered),
        "items": ordered,
        "collection_notes": errors[:10],
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(ordered)} esports headlines to {OUTPUT}")


if __name__ == "__main__":
    main()
