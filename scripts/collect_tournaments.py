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

def fetch_tournament_matches(tournament_id):
    url=f"{API}/matches/past?filter[tournament_id]={tournament_id}&per_page=100&sort=begin_at"
    req=urllib.request.Request(url,headers={"Accept":"application/json","Authorization":f"Bearer {TOKEN}","User-Agent":"NINE-EsportsCalendar/2.1"})
    with urllib.request.urlopen(req,timeout=35) as r:
        data=json.loads(r.read().decode("utf-8"))
    return data if isinstance(data,list) else []

def simplify_match(match):
    game=game_name(match)
    if not game or match.get("status")!="finished": return None
    league=match.get("league") or {}; serie=match.get("serie") or {}; tournament=match.get("tournament") or {}
    opponents=[]
    for item in match.get("opponents") or []:
        team=item.get("opponent") or {}
        if team:
            opponents.append({"id":team.get("id"),"name":team.get("name") or team.get("slug") or "Equipe","image_url":team.get("image_url")})
    results=[{"team_id":item.get("team_id"),"score":item.get("score")} for item in (match.get("results") or [])]
    winner=match.get("winner") or {}
    return {
      "id":match.get("id"),"name":match.get("name") or "Partida encerrada","game":game,
      "status":"finished","begin_at":match.get("begin_at") or match.get("scheduled_at"),"end_at":match.get("end_at"),
      "league":league.get("name"),"serie":serie.get("full_name") or serie.get("name"),
      "tournament":tournament.get("name"),"tournament_id":match.get("tournament_id") or tournament.get("id"),
      "opponents":opponents,"results":results,"winner_id":match.get("winner_id"),
      "winner_name":winner.get("name"),"winner_type":match.get("winner_type"),"forfeit":match.get("forfeit")
    }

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
      "winner_id":t.get("winner_id"),"winner_type":t.get("winner_type"),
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
    # Proteção de integridade: nunca substituir o último calendário válido por um feed vazio
    # causado por falha simultânea da API. O workflow deve falhar e gerar alerta visível.
    if not any(state not in {e.get("state") for e in errors} for state in ("running","upcoming")):
        raise SystemExit("Falha ao consultar running e upcoming; calendário anterior preservado.")
    if not records:
        raise SystemExit("A PandaScore retornou zero campeonatos ativos/próximos; calendário anterior preservado por segurança.")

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
            record=simplify_match(match)
            if record: past_matches.append(record)
        print(f"Partidas encerradas recentes: {len(past_matches)} evento(s).")
    except Exception as exc:
        errors.append({"state":"past_matches","error":type(exc).__name__})
        print(f"Partidas encerradas: {type(exc).__name__}: {exc}")

    # Complementa o histórico dos 12 torneios finalizados mais recentes.
    # Cada consulta usa apenas resultados básicos (sem detailed_stats).
    tournament_matches={}
    recent_finished=sorted(past_tournaments,key=lambda x:x.get("end_at") or x.get("begin_at") or "",reverse=True)[:12]
    known_match_ids={str(m.get("id")) for m in past_matches if m.get("id") is not None}
    for tournament in recent_finished:
        tournament_id=tournament.get("id")
        try:
            matches=[m for m in (simplify_match(raw) for raw in fetch_tournament_matches(tournament_id)) if m]
            tournament_matches[str(tournament_id)]=matches
            for match in matches:
                if match.get("id") is not None and str(match["id"]) not in known_match_ids:
                    past_matches.append(match); known_match_ids.add(str(match["id"]))
            # O campeão só é exibido quando a própria API fornece winner_id
            # ou quando há uma partida final identificável com vencedor.
            winner_id=tournament.get("winner_id")
            if winner_id is None:
                finals=[m for m in matches if "final" in (m.get("name") or "").lower()
                        and "semi" not in (m.get("name") or "").lower()
                        and "upper" not in (m.get("name") or "").lower()
                        and "lower" not in (m.get("name") or "").lower()]
                finals.sort(key=lambda m:m.get("begin_at") or "",reverse=True)
                if finals: winner_id=finals[0].get("winner_id")
            if winner_id is not None:
                tournament["winner_id"]=winner_id
                for match in matches:
                    if str(match.get("winner_id"))==str(winner_id):
                        winner=next((x for x in match.get("opponents",[]) if str(x.get("id"))==str(winner_id)),None)
                        if winner: tournament["champion"]=winner
                    finals=[m for m in matches if "final" in (m.get("name") or "").lower()
                            and "semi" not in (m.get("name") or "").lower()
                            and "upper" not in (m.get("name") or "").lower()
                            and "lower" not in (m.get("name") or "").lower()]
                    if finals:
                        final=sorted(finals,key=lambda m:m.get("begin_at") or "",reverse=True)[0]
                        loser=next((x for x in final.get("opponents",[]) if str(x.get("id"))!=str(winner_id)),None)
                        if loser: tournament["runner_up"]=loser
            print(f"Histórico do torneio {tournament_id}: {len(matches)} partida(s).")
        except Exception as exc:
            errors.append({"state":"tournament_matches","tournament_id":tournament_id,"error":type(exc).__name__})
            print(f"Histórico do torneio {tournament_id}: {type(exc).__name__}: {exc}")
    for tournament in past_tournaments:
        tournament["match_count"]=len(tournament_matches.get(str(tournament.get("id")),[]))

    tournaments=list(records.values()); tournaments.sort(key=lambda x:(x["status"]!="running",x.get("begin_at") or "9999"))
    payload={"updated_at":now.isoformat(),"provider":"PandaScore","count":len(tournaments),"tournaments":tournaments,"finished_count":len(past_tournaments),"finished_tournaments":past_tournaments,"tournament_matches":tournament_matches,
      "coverage":{"games":["CS2","League of Legends","Valorant","Dota 2","Rainbow Six Siege","PUBG: Battlegrounds"],"note":"Escudos, banners e elencos dependem dos campos fornecidos pela PandaScore para cada evento/equipe."},"errors":errors}
    OUTPUT.parent.mkdir(parents=True,exist_ok=True); OUTPUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    past_payload={"updated_at":now.isoformat(),"provider":"PandaScore","count":len(past_matches),"matches":past_matches,"errors":[]}
    PAST_MATCHES_OUTPUT.write_text(json.dumps(past_payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Feeds salvos: {len(tournaments)} ativos/próximos, {len(past_tournaments)} finalizados, {len(past_matches)} partidas encerradas; {len(errors)} erro(s).")
if __name__=="__main__": main()
