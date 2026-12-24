#!/usr/bin/env python3
"""Collect running and upcoming esports tournaments from PandaScore."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.pandascore.co"
TOKEN = os.environ.get("PANDASCORE_TOKEN", "").strip()
OUTPUT = Path("data/tournaments.json")
GAMES = {
    "counter-strike": "CS2",
    "counter-strike 2": "CS2",
    "cs:go": "CS2",
    "league of legends": "League of Legends",
    "lol": "League of Legends",
    "valorant": "Valorant",
    "dota 2": "Dota 2",
    "dota2": "Dota 2",
    "rainbow six siege": "Rainbow Six Siege",
    "rainbow six": "Rainbow Six Siege",
    "rainbow 6 siege": "Rainbow Six Siege",
}

def get_items(state: str) -> list[dict]:
    url = f"{API}/tournaments/{state}?per_page=100"
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "Authorization": f"Bearer {TOKEN}",
        "User-Agent": "NEXO-TECH-TournamentCalendar/1.0",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload if isinstance(payload, list) else []

def game_name(tournament: dict) -> str | None:
    video = tournament.get("videogame") or {}
    candidates = [video.get("name"), video.get("slug")]
    for candidate in candidates:
        if candidate:
            normalized = str(candidate).strip().lower()
            if normalized in GAMES:
                return GAMES[normalized]
    return None

def simplify(tournament: dict, state: str) -> dict | None:
    game = game_name(tournament)
    if not game:
        return None
    league = tournament.get("league") or {}
    serie = tournament.get("serie") or {}
    location = tournament.get("location") or {}
    teams = tournament.get("teams") or tournament.get("expected_roster") or []
    team_names = []
    for item in teams:
        team = item.get("team") if isinstance(item, dict) and item.get("team") else item
        if isinstance(team, dict) and team.get("name"):
            team_names.append(str(team["name"]))
    return {
        "id": tournament.get("id"),
        "name": tournament.get("name") or tournament.get("slug") or "Campeonato sem nome",
        "slug": tournament.get("slug"),
        "game": game,
        "status": "running" if state == "running" else "upcoming",
        "begin_at": tournament.get("begin_at"),
        "end_at": tournament.get("end_at"),
        "prizepool": tournament.get("prizepool"),
        "tier": tournament.get("tier"),
        "league": league.get("name"),
        "serie": serie.get("full_name") or serie.get("name"),
        "location": location.get("country") or location.get("name") or location.get("city"),
        "venue": location.get("venue"),
        "team_count": len(team_names) if team_names else tournament.get("teams_count"),
        "teams": team_names[:12],
        "has_bracket": tournament.get("has_bracket"),
        "live_supported": tournament.get("live_supported"),
        "url": tournament.get("official_url"),
    }

def main() -> None:
    if not TOKEN:
        raise SystemExit("PANDASCORE_TOKEN não está configurado nos GitHub Secrets.")
    now = datetime.now(timezone.utc)
    records: dict[str, dict] = {}
    errors = []
    for state in ("running", "upcoming"):
        try:
            raw = get_items(state)
            kept = 0
            for item in raw:
                simplified = simplify(item, state)
                if not simplified:
                    continue
                key = str(simplified.get("id") or simplified.get("slug") or "")
                if not key:
                    continue
                records[key] = simplified
                kept += 1
            print(f"Torneios {state}: {kept} evento(s) dos cinco jogos acompanhados.")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:250]
            errors.append({"state": state, "error": f"HTTP {exc.code}", "detail": detail})
            print(f"Torneios {state}: HTTP {exc.code}")
        except Exception as exc:
            errors.append({"state": state, "error": type(exc).__name__})
            print(f"Torneios {state}: {type(exc).__name__}: {exc}")
    tournaments = list(records.values())
    tournaments.sort(key=lambda t: (t["status"] != "running", t.get("begin_at") or "9999"))
    payload = {
        "updated_at": now.isoformat(),
        "provider": "PandaScore",
        "count": len(tournaments),
        "tournaments": tournaments,
        "coverage": {
            "games": ["CS2", "League of Legends", "Valorant", "Dota 2", "Rainbow Six Siege"],
            "note": "A disponibilidade de torneios varia conforme a cobertura da PandaScore; jogos sem eventos retornados não são necessariamente indisponíveis."
        },
        "errors": errors,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Feed salvo: {len(tournaments)} campeonato(s), {len(errors)} erro(s).")

if __name__ == "__main__":
    main()
