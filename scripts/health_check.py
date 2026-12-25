#!/usr/bin/env python3
"""NINE Health: validate public feeds and the published GitHub Pages site."""
from __future__ import annotations
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://henvz-maker.github.io/nexotech.github.io"
NOW = datetime.now(timezone.utc)
CHECKS = []
FAILURES = []

FEEDS = [
    ("data/live-matches.json", "matches", 30, True),
    ("data/tournaments.json", "tournaments", 120, True),
    ("data/past-matches.json", "matches", 240, False),
    ("data/esports-news.json", "items", 240, False),
    ("data/games-news.json", "items", 240, False),
    ("data/esports-articles.json", "articles", 360, False),
    ("data/games-articles.json", "articles", 360, False),
]

def add(name, status, detail, critical=False):
    CHECKS.append({"name": name, "status": status, "detail": detail})
    if critical and status == "FAIL":
        FAILURES.append(f"{name}: {detail}")

def check_feeds():
    for rel, array_key, max_age, nonempty in FEEDS:
        path = ROOT / rel
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("raiz JSON não é um objeto")
            rows = payload.get(array_key)
            if not isinstance(rows, list):
                raise ValueError(f"campo '{array_key}' ausente ou inválido")
            if nonempty and not rows:
                raise ValueError(f"feed '{array_key}' está vazio")
            stamp = payload.get("updated_at")
            if not stamp:
                raise ValueError("updated_at ausente")
            updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
            age = (NOW - updated.astimezone(timezone.utc)).total_seconds() / 60
            if age < -10:
                raise ValueError("updated_at está no futuro")
            if age > max_age:
                raise ValueError(f"dados desatualizados: {age:.0f} min (limite {max_age} min)")
            count = payload.get("count")
            if count is not None and count != len(rows):
                raise ValueError(f"count={count}, mas {len(rows)} registros encontrados")
            add(rel, "PASS", f"{len(rows)} registros; atualizado há {age:.0f} min")
        except Exception as exc:
            add(rel, "FAIL", str(exc), critical=True)

def check_url(path):
    url = BASE_URL + path
    req = urllib.request.Request(url, headers={"User-Agent": "NINE-Health/1.0"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            code = response.status
            if code < 200 or code >= 400:
                raise ValueError(f"HTTP {code}")
            # Read a small amount to ensure a response body is actually served.
            response.read(256)
            add(url, "PASS", f"HTTP {code}")
    except Exception as exc:
        add(url, "FAIL", str(exc), critical=True)

def main():
    check_feeds()
    for path in ("/", "/ao-vivo.html", "/campeonatos.html"):
        check_url(path)

    passed = sum(x["status"] == "PASS" for x in CHECKS)
    failed = sum(x["status"] == "FAIL" for x in CHECKS)
    report = {
        "service": "NINE Health",
        "checked_at": NOW.isoformat(),
        "status": "critical" if FAILURES else "healthy",
        "passed": passed,
        "failed": failed,
        "checks": CHECKS,
    }
    out = ROOT / "health-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("## NINE Health")
    print(f"**Status:** {'CRÍTICO' if FAILURES else 'SAUDÁVEL'} — {passed} verificações aprovadas; {failed} falhas.")
    print("| Verificação | Resultado | Detalhe |")
    print("|---|---|---|")
    for item in CHECKS:
        print(f"| {item['name']} | {item['status']} | {item['detail'].replace('|', '/')} |")
    if FAILURES:
        print("\n### Falhas que exigem atenção")
        for failure in FAILURES:
            print(f"- {failure}")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
