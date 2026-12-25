#!/usr/bin/env python3
"""Collect running esports matches from PandaScore into a public, token-free JSON feed."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.pandascore.co"
TOKEN = os.environ.get("PANDASCORE_TOKEN", "").strip()
OUTPUT = Path("data/live-matches.json")

# PandaScore's public plan reference currently documents these four game endpoints.
GAMES = [
    {"name": "CS2", "slug": "csgo", "endpoint": "csgo"},
    {"name": "League of Legends", "slug": "lol", "endpoint": "lol"},
    {"name": "Valorant", "slug": "valorant", "endpoint": "valorant"},
    {"name": "Dota 2", "slug": "dota2", "endpoint": "dota2"},
    {"name": "PUBG: Battlegrounds", "slug": "pubg", "endpoint": "pubg"},
]

def fetch_running(endpoint: str) -> list[dict]:
    url = f"{API}/{endpoint}/matches/running?per_page=50"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {TOKEN}",
            "User-Agent": "NEXO-TECH-Live/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload if isinstance(payload, list) else []

def team_names(match: dict) -> list[str]:
    names = []
    for item in match.get("opponents") or []:
        opponent = item.get("opponent") or {}
        name = opponent.get("name")
        if name:
            names.append(str(name))
    return names

def fetch_team(team_id: int) -> dict:
    url = f"{API}/teams/{team_id}"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {TOKEN}",
            "User-Agent": "NEXO-TECH-Live/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload if isinstance(payload, dict) else {}

def simplify(game: str, match: dict, team_cache: dict[int, dict]) -> dict:
    opponents = []
    for item in match.get("opponents") or []:
        opponent = item.get("opponent") or {}
        if opponent:
            team_id = opponent.get("id")
            team_data = {}
            if isinstance(team_id, int):
                if team_id not in team_cache:
                    try:
                        team_cache[team_id] = fetch_team(team_id)
                    except Exception as exc:
                        print(f"Roster indisponível para equipe {team_id}: {type(exc).__name__}")
                        team_cache[team_id] = {}
                team_data = team_cache[team_id]
            players_source = opponent.get("players") or team_data.get("players") or []
            players = []
            for player_item in players_source:
                player = player_item.get("player") if isinstance(player_item, dict) and "player" in player_item else player_item
                if not isinstance(player, dict):
                    continue
                players.append({
                    "id": player.get("id"),
                    "name": player.get("name") or player.get("slug") or "Jogador",
                    "image_url": player.get("image_url"),
                    "nationality": player.get("nationality"),
                    "role": player.get("role"),
                })
            opponents.append({
                "id": team_id,
                "name": opponent.get("name") or "Equipe a confirmar",
                "acronym": opponent.get("acronym"),
                "image_url": opponent.get("image_url"),
                "players": players,
            })
    results = []
    for result in match.get("results") or []:
        results.append({
            "team_id": result.get("team_id"),
            "score": result.get("score"),
        })
    league = match.get("league") or {}
    serie = match.get("serie") or {}
    tournament = match.get("tournament") or {}
    videogame = match.get("videogame") or {}
    streams = []
    for stream in match.get("streams_list") or []:
        if stream.get("raw_url") or stream.get("embed_url"):
            streams.append({
                "language": stream.get("language"),
                "main": stream.get("main"),
                "url": stream.get("raw_url") or stream.get("embed_url"),
            })
    return {
        "id": match.get("id"),
        "game": game,
        "name": match.get("name"),
        "status": match.get("status"),
        "begin_at": match.get("begin_at"),
        "scheduled_at": match.get("scheduled_at"),
        "match_type": match.get("match_type"),
        "number_of_games": match.get("number_of_games"),
        "opponents": opponents,
        "results": results,
        "league": league.get("name"),
        "serie": serie.get("full_name") or serie.get("name"),
        "tournament": tournament.get("name"),
        "videogame": videogame.get("name"),
        "streams": streams,
        "url": match.get("official_url"),
    }

def main() -> None:
    if not TOKEN:
        raise SystemExit("PANDASCORE_TOKEN não está configurado nos GitHub Secrets.")

    now = datetime.now(timezone.utc)
    matches: list[dict] = []
    errors: list[dict] = []

    team_cache: dict[int, dict] = {}
    for game in GAMES:
        try:
            records = fetch_running(game["endpoint"])
            matches.extend(simplify(game["name"], match, team_cache) for match in records)
            print(f'{game["name"]}: {len(records)} partida(s) em andamento.')
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            errors.append({"game": game["name"], "error": f"HTTP {exc.code}", "detail": detail})
            print(f'{game["name"]}: HTTP {exc.code}')
        except Exception as exc:
            errors.append({"game": game["name"], "error": type(exc).__name__})
            print(f'{game["name"]}: {type(exc).__name__}: {exc}')

    matches.sort(key=lambda item: item.get("begin_at") or "")
    payload = {
        "updated_at": now.isoformat(),
        "provider": "PandaScore",
        "count": len(matches),
        "matches": matches,
        "coverage": {
            "available_games": ["CS2", "League of Legends", "Valorant", "Dota 2", "PUBG: Battlegrounds"],
            "unavailable_games": [{
                "game": "Rainbow Six Siege",
                "reason": "O catálogo público e a referência de planos consultados da PandaScore não documentam endpoint de partidas para Rainbow Six Siege.",
            }],
        },
        "errors": errors,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Feed salvo: {len(matches)} partida(s), {len(errors)} erro(s).")

if __name__ == "__main__":
    main()
