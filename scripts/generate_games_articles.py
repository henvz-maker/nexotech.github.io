#!/usr/bin/env python3
"""Generate source-linked PC and console gaming briefs."""
from __future__ import annotations
import json, os
from datetime import datetime, timezone
from pathlib import Path
from generate_esports_articles import (
    load_json, generate, fallback_brief, resolve_publisher_url, validate_publisher_url,
    find_article_image, find_commons_image, find_openverse_image
)

INPUT=Path("data/games-news.json")
OUTPUT=Path("data/games-articles.json")
MAX_PER_RUN=int(os.getenv("MAX_GAMES_ARTICLES_PER_RUN","8"))

def main():
    api_key=os.getenv("OPENAI_API_KEY")
    if not api_key: raise SystemExit("OPENAI_API_KEY não configurada nos GitHub Actions Secrets.")
    feed=load_json(INPUT,{"items":[]})
    existing=load_json(OUTPUT,{"articles":[]})
    articles=existing.get("articles",[])
    known={a.get("source_url") for a in articles}
    pending=[x for x in feed.get("items",[]) if x.get("url") and x["url"] not in known][:MAX_PER_RUN]
    added=0
    for item in pending:
        try:
            publisher_url=validate_publisher_url(resolve_publisher_url(item["url"]))
            try:
                generated=generate(item,api_key)
            except Exception as generation_error:
                print(f"IA indisponível para '{item.get('title','')}': {type(generation_error).__name__}")
                generated=None
            if not generated:
                generated=fallback_brief(item)
                print("Publicada como nota breve, sem ampliar fatos: "+item.get("title",""))
            image_url=item.get("image_url") or (find_article_image(publisher_url) if publisher_url else None)
            image_fallback=None
            if not image_url:
                fallback_article={"game":item.get("platform","PC"),"title":generated.get("title") or item.get("title")}
                image_fallback=find_commons_image(fallback_article)
                if not image_fallback:
                    image_fallback=find_openverse_image(fallback_article)
                image_url=image_fallback.get("image_url") if image_fallback else None
            article={
                "id":item["url"],"platform":item.get("platform","PC"),
                "game":item.get("platform","PC"),"title":generated["title"].strip(),
                "excerpt":generated["excerpt"].strip(),"body":generated["body"].strip(),
                "source":item.get("source","Fonte original"),"source_url":item["url"],
                "publisher_url":publisher_url,"link_status":"resolved" if publisher_url else "unavailable",
                "brief_status":generated.get("brief_status","complete"),
                "published_at":item.get("published_at"),
                "generated_at":datetime.now(timezone.utc).isoformat()
            }
            if image_url:
                article["image_url"]=image_url
                if image_fallback:
                    article.update(image_fallback)
                else:
                    article["image_credit"]=article["source"]
                    article["image_origin"]="Publisher"
            articles.insert(0,article); known.add(item["url"]); added+=1
        except Exception as exc:
            print(f"Falha ao gerar '{item.get('title','')}': {type(exc).__name__}: {exc}")
    # Repair legacy records so public pages can use publisher URLs.
    for article in articles:
        if not article.get("publisher_url"):
            direct=resolve_publisher_url(article.get("source_url"))
            if direct:
                direct=validate_publisher_url(direct)
                if direct:
                    article["publisher_url"]=direct
                    article["link_status"]="resolved"
                else:
                    article["link_status"]="unavailable"
    articles=articles[:300]
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    OUTPUT.write_text(json.dumps({"updated_at":datetime.now(timezone.utc).isoformat(),
        "count":len(articles),"articles":articles},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Novas matérias de Games: {added}; total no arquivo: {len(articles)}")

if __name__=="__main__": main()
