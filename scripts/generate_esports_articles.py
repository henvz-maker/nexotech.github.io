#!/usr/bin/env python3
"""Generate short, source-linked esports briefs from newly collected RSS items."""
from __future__ import annotations
import json, os, urllib.request
from datetime import datetime, timezone
from pathlib import Path

INPUT = Path("data/esports-news.json")
OUTPUT = Path("data/esports-articles.json")
MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
MAX_PER_RUN = int(os.getenv("MAX_ARTICLES_PER_RUN", "8"))
API_URL = "https://api.openai.com/v1/responses"

def load_json(path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback

def response_text(data):
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    return "\n".join(part.get("text", "") for item in data.get("output", [])
        for part in item.get("content", []) if part.get("type") == "output_text")

def generate(item, api_key):
    prompt = f"""
Você é editor do NEXO TECH. Escreva uma nota curta e original em português brasileiro
usando SOMENTE os dados abaixo. Não invente placares, datas, declarações, nomes ou contexto.
O resumo RSS pode ser apenas um título; não amplie fatos não confirmados.
Se não houver informação suficiente para pelo menos um parágrafo factual, responda
somente: {{"publish": false}}. Não copie frases extensas da fonte.

Jogo: {item.get("game", "")}
Título da fonte: {item.get("title", "")}
Trecho RSS: {item.get("summary", "")}
Veículo: {item.get("source", "")}
Data: {item.get("published_at", "")}

Responda SOMENTE JSON válido:
{{"publish": true, "title": "...", "excerpt": "...", "body": "nota de 1 a 3 parágrafos"}}
"""
    payload = {"model": MODEL, "input": prompt, "max_output_tokens": 650}
    req = urllib.request.Request(API_URL, data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST")
    with urllib.request.urlopen(req, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))
    article = json.loads(response_text(result).strip())
    if not article.get("publish"):
        return None
    if not all(isinstance(article.get(k), str) and article[k].strip()
               for k in ("title", "excerpt", "body")):
        return None
    return article

def main():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY não configurada nos GitHub Actions Secrets.")
    feed = load_json(INPUT, {"items": []})
    existing = load_json(OUTPUT, {"articles": []})
    articles = existing.get("articles", [])
    known = {a.get("source_url") for a in articles}
    pending = [x for x in feed.get("items", []) if x.get("url") and x["url"] not in known][:MAX_PER_RUN]
    added = 0
    for item in pending:
        try:
            generated = generate(item, api_key)
            if not generated:
                print("Ignorada por falta de dados suficientes: " + item.get("title", ""))
                continue
            articles.insert(0, {
                "id": item["url"], "game": item.get("game", "E-sports"),
                "title": generated["title"].strip(), "excerpt": generated["excerpt"].strip(),
                "body": generated["body"].strip(), "source": item.get("source", "Fonte original"),
                "source_url": item["url"], "published_at": item.get("published_at"),
                "generated_at": datetime.now(timezone.utc).isoformat()
            })
            known.add(item["url"])
            added += 1
        except Exception as exc:
            print(f"Falha ao gerar '{item.get('title', '')}': {type(exc).__name__}: {exc}")
    articles = articles[:300]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(articles), "articles": articles}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"Novas matérias: {added}; total no arquivo: {len(articles)}")

if __name__ == "__main__":
    main()
