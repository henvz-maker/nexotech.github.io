#!/usr/bin/env python3
"""Collect PC and console gaming headlines for NEXO TECH."""
from __future__ import annotations
import json, re, html, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

FEEDS = {
    "PC": ['PC gaming news Steam Epic Games releases updates -mobile -Android -iOS',
           'PC games lançamento atualização novidades Brasil -mobile -celular'],
    "PlayStation": ['PlayStation 5 PS5 games news releases updates Sony -mobile',
                    'PlayStation jogos lançamento atualização Brasil PS5'],
    "Xbox": ['Xbox Series X S games news Game Pass releases updates -mobile',
             'Xbox jogos lançamento atualização Brasil Game Pass'],
    "Nintendo": ['Nintendo Switch games news releases updates Nintendo -mobile',
                 'Nintendo Switch jogos lançamento atualização Brasil'],
}
BASE="https://news.google.com/rss/search"
OUTPUT=Path("data/games-news.json")
MAX_AGE=timedelta(days=4)
MAX_ITEMS=100

def clean(value):
    return re.sub(r"\\s+"," ",html.unescape(value or "")).strip()

def fetch(query):
    params=urllib.parse.urlencode({"q":query,"hl":"pt-BR","gl":"BR","ceid":"BR:pt-419"})
    req=urllib.request.Request(f"{BASE}?{params}",headers={"User-Agent":"NEXO-TECH-NewsBot/1.0"})
    with urllib.request.urlopen(req,timeout=25) as response:
        return response.read()

def parse_date(value):
    try:
        dt=parsedate_to_datetime(value)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError,ValueError,OverflowError):
        return None

def main():
    now=datetime.now(timezone.utc); cutoff=now-MAX_AGE
    items={}; errors=[]
    for platform,queries in FEEDS.items():
        for query in queries:
            try:
                root=ET.fromstring(fetch(query))
                for node in root.findall("./channel/item"):
                    title=clean(node.findtext("title")); link=clean(node.findtext("link"))
                    description=clean(node.findtext("description"))
                    published=parse_date(clean(node.findtext("pubDate")))
                    source_node=node.find("source")
                    source=clean(source_node.text if source_node is not None else "") or "Google Notícias"
                    if not title or not link or not published or published<cutoff: continue
                    # Exclude obvious competitive-scene headlines from the general games desk.
                    if re.search(r"\\b(esports?|e-sports|campeonato|qualificat[oó]ria|roster|line[- ]?up)\\b",title,re.I):
                        continue
                    items.setdefault(link.split("&",1)[0],{
                        "id":link.split("&",1)[0],"platform":platform,"game":platform,
                        "title":title,"summary":re.sub(r"<[^>]+>"," ",description),
                        "source":source,"url":link,"published_at":published.isoformat()
                    })
                time.sleep(0.35)
            except Exception as exc:
                errors.append(f"{platform}: {type(exc).__name__}")
    ordered=sorted(items.values(),key=lambda x:x["published_at"],reverse=True)[:MAX_ITEMS]
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps({"updated_at":now.isoformat(),"count":len(ordered),
        "items":ordered,"collection_notes":errors[:10]},ensure_ascii=False,indent=2)+"\\n",encoding="utf-8")
    print(f"Salvas {len(ordered)} manchetes de PC e consoles em {OUTPUT}")

if __name__=="__main__": main()
