#!/usr/bin/env python3
"""Collect running and upcoming esports tournaments from PandaScore."""
from __future__ import annotations
import json, os, urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

API="https://api.pandascore.co"
TOKEN=os.environ.get("PANDASCORE_TOKEN","").strip()
OUTPUT=Path("data/tournaments.json")
PAST_MATCHES_OUTPUT=Path("data/past-matches.json")
GAMES={"counter-strike":"CS2","counter-strike 2":"CS2","cs:go":"CS2","league of legends":"League of Legends","lol":"League of Legends","valorant":"Valorant","dota 2":"Dota 2","dota2":"Dota 2","rainbow six siege":"Rainbow Six Siege","rainbow six":"Rainbow Six Siege","rainbow 6 siege":"Rainbow Six Siege","pubg":"PUBG: Battlegrounds","pubg: battlegrounds":"PUBG: Battlegrounds","playerunknown's battlegrounds":"PUBG: Battlegrounds"}

def get_items(resource,state):
    req=urllib.request.Request(f"{API}/{resource}/{state}?per_page=100&sort=-begin_at",headers={"Accept":"application/json","Authorization":f"Bearer {TOKEN}","User-Agent":"NINE-EsportsCalendar/2.1"})
    with urllib.request.urlopen(req,timeout=35) as r:
        data=json.loads(r.read().decode("utf-8"))
    return data if isinstance(data,list) else []

def game_name(t):
    video=t.get("videogame") or {}
    for value in (video.get("name"),video.get("slug")):
        if value and str(value).strip().lower() in GAMES:
            return GAMES[str(value).strip().lower()]
    return None

def clean_player(p):
    if not isinstance(p,dict): return None
    return {k:p.get(src) for k,src in (("id","id"),("name","name"),("nickname","slug"),("image_url","image_url"),("nationality","nationality"),("role","role")) if p.get(src) is not None}

def clean_team(item):
    team=item.get("team") if isinstance(item,dict) and isinstance(item.get("team"),dict) else item
    if not isinstance(team,dict): return None
    name=team.get("name") or team.get("acronym")
    if not name: return None
    players=team.get("players") or []
    return {"id":team.get("id"),"name":name,"acronym":team.get("acronym"),"image_url":team.get("image_url"),"location":team.get("location"),"players":[p for p in (clean_player(x) for x in players) if p][:12]}

def simplify(t,state):
    game=game_name(t)
    if not game: return None
    league=t.get("league") or {}; serie=t.get("serie") or {}; loc=t.get("location") or {}; video=t.get("videogame") or {}
    raw_teams=t.get("teams") or t.get("expected_roster") or []
    teams=[x for x in (clean_team(item) for item in raw_teams) if x]
    return {
      "id":t.get("id"),"name":t.get("name") or t.get("slug") or "Campeonato sem nome","slug":t.get("slug"),"game":game,
      "status":state if state in ("running","upcoming","finished") else "upcoming","begin_at":t.get("begin_at"),"end_at":t.get("end_at"),
      "prizepool":t.get("prizepool"),"tier":t.get("tier"),"league":league.get("name"),"serie":serie.get("full_name") or serie.get("name"),
      "location":loc.get("country") or loc.get("name") or loc.get("city"),"venue":loc.get("venue"),
      "team_count":len(teams) if teams else t.get("teams_count"),"teams":teams[:32],
      "has_bracket":t.get("has_bracket"),"live_supported":t.get("live_supported"),"url":t.get("official_url"),
      "image_url":t.get("image_url") or serie.get("image_url") or league.get("image_url"),
      "league_image_url":league.get("image_url"),"serie_image_url":serie.get("image_url"),"game_image_url":video.get("image_url"),
      "format":t.get("match_type") or t.get("format"),"description":t.get("description")
    }

def main():
    if not TOKEN: raise SystemExit("PANDASCORE_TOKEN não está configurado nos GitHub Secrets.")
    now=datetime.now(timezone.utc); records={}; errors=[]
    for state in ("running","upcoming"):
        try:
            raw=get_items("tournaments",state); kept=0
            for item in raw:
                record=simplify(item,state)
                key=str((record or {}).get("id") or (record or {}).get("slug") or "")
                if key: records[key]=record; kept+=1
            print(f"Torneios {state}: {kept} evento(s).")
        except urllib.error.HTTPError as exc:
            errors.append({"state":state,"error":f"HTTP {exc.code}","detail":exc.read().decode("utf-8",errors="replace")[:250]})
            print(f"Torneios {state}: HTTP {exc.code}")
        except Exception as exc:
            errors.append({"state":state,"error":type(exc).__name__}); print(f"Torneios {state}: {type(exc).__name__}: {exc}")
    # Histórico básico de torneios e partidas, sem solicitar estatísticas pós-jogo pagas.
    past_tournaments=[]
    try:
        for item in get_items("tournaments","past"):
            record=simplify(item,"finished")
            if record and record.get("id") is not None:
                past_tournaments.append(record)
        print(f"Torneios finalizados: {len(past_tournaments)} evento(s).")
    except Exception as exc:
        errors.append({"state":"past_tournaments","error":type(exc).__name__})
        print(f"Torneios finalizados: {type(exc).__name__}: {exc}")

    past_matches=[]
    try:
        for match in get_items("matches","past"):
            video=match.get("videogame") or {}
            game=None
            for value in (video.get("name"),video.get("slug")):
                if value and str(value).strip().lower() in GAMES:
                    game=GAMES[str(value).strip().lower()]
                    break
            if not game or match.get("status")!="finished":
                continue
            league=match.get("league") or {}; serie=match.get("serie") or {}; tournament=match.get("tournament") or {}
            opponents=[]
            for item in match.get("opponents") or []:
                team=item.get("opponent") or {}
                if team:
                    opponents.append({"id":team.get("id"),"name":team.get("name") or team.get("slug") or "Equipe","image_url":team.get("image_url")})
            results=[{"team_id":item.get("team_id"),"score":item.get("score")} for item in (match.get("results") or [])]
            past_matches.append({
                "id":match.get("id"),"name":match.get("name") or "Partida encerrada","game":game,
                "status":"finished","begin_at":match.get("begin_at") or match.get("scheduled_at"),"end_at":match.get("end_at"),
                "league":league.get("name"),"serie":serie.get("full_name") or serie.get("name"),
                "tournament":tournament.get("name"),"tournament_id":tournament.get("id"),
                "opponents":opponents,"results":results,"winner_id":match.get("winner_id"),
                "winner_type":match.get("winner_type"),"forfeit":match.get("forfeit")
            })
        print(f"Partidas encerradas: {len(past_matches)} evento(s).")
    except Exception as exc:
        errors.append({"state":"past_matches","error":type(exc).__name__})
        print(f"Partidas encerradas: {type(exc).__name__}: {exc}")

    tournaments=list(records.values()); tournaments.sort(key=lambda x:(x["status"]!="running",x.get("begin_at") or "9999"))
    payload={"updated_at":now.isoformat(),"provider":"PandaScore","count":len(tournaments),"tournaments":tournaments,"finished_count":len(past_tournaments),"finished_tournaments":past_tournaments,
      "coverage":{"games":["CS2","League of Legends","Valorant","Dota 2","Rainbow Six Siege","PUBG: Battlegrounds"],"note":"Escudos, banners e elencos dependem dos campos fornecidos pela PandaScore para cada evento/equipe."},"errors":errors}
    OUTPUT.parent.mkdir(parents=True,exist_ok=True); OUTPUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    past_payload={"updated_at":now.isoformat(),"provider":"PandaScore","count":len(past_matches),"matches":past_matches,"errors":[]}
    PAST_MATCHES_OUTPUT.write_text(json.dumps(past_payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Feeds salvos: {len(tournaments)} ativos/próximos, {len(past_tournaments)} finalizados, {len(past_matches)} partidas encerradas; {len(errors)} erro(s).")
if __name__=="__main__": main()
