#!/usr/bin/env python3
"""Generate short, source-linked esports briefs from newly collected RSS items."""
from __future__ import annotations
import json, os, re, html, urllib.request, urllib.parse
from html.parser import HTMLParser
from urllib.parse import urlparse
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

class ImageMetaParser(HTMLParser):
    """Read only social-preview image metadata; never copy article text."""
    def __init__(self):
        super().__init__()
        self.image = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta":
            return
        values = {str(k).lower(): str(v) for k, v in attrs if k and v}
        key = (values.get("property") or values.get("name") or "").lower()
        if key in ("og:image", "og:image:url", "twitter:image", "twitter:image:src"):
            candidate = values.get("content", "").strip()
            if candidate and not candidate.lower().startswith("data:"):
                self.image = candidate


def resolve_publisher_url(article_url):
    """Resolve opaque Google News RSS links to the publisher URL."""
    if not article_url:
        return None
    parsed = urlparse(article_url)
    host = (parsed.hostname or "").lower()
    if host and host != "news.google.com" and not host.endswith(".google.com"):
        return article_url
    if host != "news.google.com" or "/rss/articles/" not in parsed.path:
        return None

    article_id = parsed.path.rstrip("/").split("/")[-1]
    if not article_id:
        return None
    user_agent = "Mozilla/5.0 (compatible; NEXO-TECH-NewsBot/1.0)"
    cookie = "CONSENT=YES+cb; SOCS=CAI"
    page_request = urllib.request.Request(
        f"https://news.google.com/rss/articles/{article_id}",
        headers={"User-Agent": user_agent, "Cookie": cookie},
    )
    try:
        with urllib.request.urlopen(page_request, timeout=20) as response:
            page = response.read(900_000).decode("utf-8", errors="replace")
        signature_match = re.search(r'data-n-a-sg="([^"]+)"', page)
        timestamp_match = re.search(r'data-n-a-ts="([^"]+)"', page)
        if not signature_match or not timestamp_match:
            print(f"Google News não forneceu assinatura para: {article_url}")
            return None
        signature = signature_match.group(1)
        timestamp = timestamp_match.group(1)
        inner = (
            '["garturlreq",[["X","X",["X","X"],null,null,1,1,"BR:pt-419",null,1,'
            'null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],'
            f'"{article_id}",{timestamp},"{signature}"]'
        )
        body = urllib.parse.urlencode({
            "f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])
        }).encode()
        decode_request = urllib.request.Request(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute?rpcids=Fbv4je",
            data=body,
            headers={
                "User-Agent": user_agent,
                "Cookie": cookie,
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            },
            method="POST",
        )
        with urllib.request.urlopen(decode_request, timeout=20) as response:
            raw = response.read().decode("utf-8", errors="replace")
        payload = raw.split("\n\n", 1)
        if len(payload) != 2:
            print(f"Resposta inesperada ao resolver Google News: {article_url}")
            return None
        rows = json.loads(payload[1])
        row = rows[0][2]
        if not row:
            print(f"Google News não retornou URL original: {article_url}")
            return None
        publisher_url = json.loads(row)[1]
        resolved = urlparse(publisher_url)
        resolved_host = (resolved.hostname or "").lower()
        if resolved.scheme != "https" or not resolved_host or resolved_host == "news.google.com" or resolved_host.endswith(".google.com"):
            return None
        return publisher_url
    except Exception as exc:
        print(f"Não foi possível resolver link do Google News: {type(exc).__name__}")
        return None


def validate_publisher_url(article_url):
    """Check that a publisher URL resolves before making it clickable."""
    if not article_url:
        return None
    parsed = urlparse(article_url)
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    request = urllib.request.Request(article_url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; NINE-NewsBot/1.0)",
        "Range": "bytes=0-0",
    })
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            final_url = response.geturl()
            final = urlparse(final_url)
            if response.status < 400 and final.scheme == "https" and final.hostname:
                return final_url
            return None
    except urllib.error.HTTPError as exc:
        # Some publishers block automated readers but still serve human browsers.
        if exc.code in (403, 405, 429):
            return article_url
        return None
    except Exception as exc:
        print(f"Link da fonte não validado: {type(exc).__name__}")
        return None


def find_article_image(article_url):
    """Read social-preview metadata from the publisher's own article page."""
    if not article_url:
        return None
    request = urllib.request.Request(article_url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; NEXO-TECH-NewsBot/1.0)",
        "Accept": "text/html,application/xhtml+xml"
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            final_url = response.geturl()
            final_host = (urlparse(final_url).hostname or "").lower()
            if (final_host == "news.google.com" or final_host.endswith(".google.com")
                    or final_host.endswith(".googleusercontent.com")
                    or final_host.endswith(".gstatic.com")):
                return None
            content_type = response.headers.get("Content-Type", "").lower()
            if "text/html" not in content_type:
                return None
            page = response.read(900_000).decode("utf-8", errors="replace")
        parser = ImageMetaParser()
        parser.feed(page)
        image_url = urllib.parse.urljoin(final_url, parser.image or "")
        parsed_image = urlparse(image_url)
        image_host = (parsed_image.hostname or "").lower()
        if (parsed_image.scheme not in ("https", "http") or not image_host
                or image_host == "google.com" or image_host.endswith(".google.com")
                or image_host.endswith(".googleusercontent.com")
                or image_host.endswith(".gstatic.com")):
            return None
        return image_url
    except Exception as exc:
        print(f"Imagem indisponível para {article_url}: {type(exc).__name__}")
        return None


def clean_metadata(value):
    value = re.sub(r"<[^>]+>", "", str(value or ""))
    return re.sub(r"\s+", " ", urllib.parse.unquote(value)).strip()


def find_commons_image(article):
    """Find a relevant, openly licensed fallback image on Wikimedia Commons."""
    game = str(article.get("game") or "").strip()
    title = str(article.get("title") or "").strip()
    game_terms = {
        "Counter-Strike 2": ["Counter-Strike 2", "Counter-Strike Global Offensive"],
        "CS2": ["Counter-Strike 2", "Counter-Strike Global Offensive"],
        "League of Legends": ["League of Legends", "League of Legends logo"],
        "Valorant": ["Valorant game", "Valorant esports"],
        "Dota 2": ["Dota 2", "Dota 2 logo"],
        "Rainbow Six Siege": ["Tom Clancy Rainbow Six Siege", "Rainbow Six Siege logo"],
    }
    fallback_terms = next((v for k, v in game_terms.items()
                           if k.lower() in game.lower()), ["esports video game"])
    searches = []
    if title:
        # Avoid an exact full-headline query: Commons often indexes game names,
        # teams and logos rather than current news headlines.
        searches.append(fallback_terms[0] + " " + " ".join(title.split()[:3]))
    searches.extend(fallback_terms)
    allowed_licenses = ("CC BY", "CC BY-SA", "CC0", "Public domain")
    user_agent = "NEXO-TECH-NewsBot/1.0 (news image attribution; GitHub Pages project)"

    for search_term in searches:
        params = urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": search_term,
            "gsrnamespace": 6, "gsrlimit": 10, "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1200, "format": "json"
        })
        request = urllib.request.Request(
            "https://commons.wikimedia.org/w/api.php?" + params,
            headers={"User-Agent": user_agent, "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})
            for page in pages.values():
                info_list = page.get("imageinfo", [])
                if not info_list:
                    continue
                info = info_list[0]
                original = info.get("url", "")
                thumbnail = info.get("thumburl", original)
                parsed = urlparse(thumbnail)
                if (parsed.scheme != "https" or not parsed.hostname
                        or not parsed.path.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))):
                    continue
                metadata = info.get("extmetadata", {})
                license_name = clean_metadata(
                    metadata.get("LicenseShortName", {}).get("value", "")
                )
                if not any(license_name.startswith(name) for name in allowed_licenses):
                    continue
                artist = clean_metadata(metadata.get("Artist", {}).get("value", ""))
                credit = artist or "Wikimedia Commons"
                return {
                    "image_url": thumbnail,
                    "image_credit": f"{credit} — {license_name}",
                    "image_origin": "Wikimedia Commons",
                    "image_license": license_name,
                    "image_page": info.get("descriptionurl") or page.get("title")
                }
        except Exception as exc:
            print(f"Busca de imagem no Wikimedia Commons falhou: {type(exc).__name__}")
            continue
    print(f"Nenhuma imagem Commons com licença compatível para: {game} — {title}")
    return None



def find_openverse_image(article):
    """Find a relevant image with a reusable CC/PD license via Openverse."""
    game = str(article.get("game") or "").strip()
    terms = {
        "CS2": ["Counter-Strike 2 esports", "Counter-Strike Global Offensive gameplay"],
        "Counter-Strike 2": ["Counter-Strike 2 esports", "Counter-Strike Global Offensive gameplay"],
        "League of Legends": ["League of Legends esports", "League of Legends gameplay"],
        "Valorant": ["Valorant esports", "Valorant gameplay"],
        "Dota 2": ["Dota 2 esports", "Dota 2 gameplay"],
        "Rainbow Six Siege": ["Rainbow Six Siege esports", "Rainbow Six Siege gameplay"],
    }
    searches = next((v for k, v in terms.items() if k.lower() in game.lower()),
                    [f"{game} esports", f"{game} video game"])
    user_agent = "NEXO-TECH-NewsBot/1.0 (openly licensed news images)"
    for search_term in searches:
        params = urllib.parse.urlencode({
            "q": search_term,
            "license": "by,by-sa,cc0,pdm",
            "mature": "false",
            "page_size": 10,
            "aspect_ratio": "wide",
            "extension": "jpg,jpeg,png,webp",
        })
        request = urllib.request.Request(
            "https://api.openverse.org/v1/images/?" + params,
            headers={"User-Agent": user_agent, "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
            for result in data.get("results", []):
                image_url = result.get("url") or result.get("thumbnail")
                parsed = urlparse(image_url or "")
                filetype = str(result.get("filetype") or "").lower()
                if (parsed.scheme != "https" or not parsed.hostname
                        or not (filetype.startswith("image/") or
                                parsed.path.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))):
                    continue
                license_slug = str(result.get("license") or "").lower()
                if license_slug not in ("by", "by-sa", "cc0", "pdm"):
                    continue
                license_version = str(result.get("license_version") or "").strip()
                license_label = {
                    "by": "CC BY", "by-sa": "CC BY-SA",
                    "cc0": "CC0", "pdm": "Public Domain Mark"
                }.get(license_slug, license_slug)
                if license_version:
                    license_label += " " + license_version
                creator = clean_metadata(result.get("creator") or "")
                title = clean_metadata(result.get("title") or "")
                credit = creator or "Autor não identificado"
                landing = result.get("foreign_landing_url") or result.get("detail_url")
                return {
                    "image_url": image_url,
                    "image_credit": f"{title + ' — ' if title else ''}{credit} — {license_label} (Openverse)",
                    "image_origin": "Openverse",
                    "image_license": license_label,
                    "image_license_url": result.get("license_url"),
                    "image_page": landing,
                    "image_creator_url": result.get("creator_url"),
                }
        except Exception as exc:
            print(f"Busca de imagem no Openverse falhou ({search_term}): {type(exc).__name__}")
    print(f"Nenhuma imagem Openverse com licença compatível para: {game}")
    return None


def fallback_brief(item):
    """Keep a sourced headline visible without inventing facts when RSS is thin."""
    title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
    summary = html.unescape(re.sub(r"<[^>]+>", " ", str(item.get("summary") or "")))
    summary = re.sub(r"\s+", " ", summary).strip()
    summary = summary[:700]
    if summary and len(summary) >= 45:
        excerpt = summary
        body = (summary + "\n\nEsta nota foi montada a partir do resumo disponibilizado no feed. "
                "Consulte a publicação original para acompanhar a atualização completa.")
    else:
        excerpt = "Manchete identificada no feed; os detalhes ainda não foram confirmados."
        body = ("A manchete foi identificada na fonte " + str(item.get("source") or "original") +
                ", mas o resumo disponível não contém informações suficientes para ampliar a notícia. "
                "O NINE manterá o registro sem acrescentar detalhes não confirmados.")
    return {"title": title, "excerpt": excerpt, "body": body, "brief_status": "limited_source_data"}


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
            publisher_url = validate_publisher_url(resolve_publisher_url(item["url"]))
            try:
                generated = generate(item, api_key)
            except Exception as generation_error:
                print(f"IA indisponível para '{item.get('title', '')}': {type(generation_error).__name__}")
                generated = None
            if not generated:
                generated = fallback_brief(item)
                print("Publicada como nota breve, sem ampliar fatos: " + item.get("title", ""))
            # Prefer the publisher's canonical URL over the Google News redirect.

            image_url = item.get("image_url") or find_article_image(publisher_url)
            image_fallback = None
            if not image_url:
                fallback_article = {
                    "game": item.get("game"),
                    "title": generated.get("title") or item.get("title")
                }
                image_fallback = find_commons_image(fallback_article)
                if not image_fallback:
                    image_fallback = find_openverse_image(fallback_article)
                image_url = image_fallback.get("image_url") if image_fallback else None
            new_article = {
                "id": item["url"], "game": item.get("game", "E-sports"),
                "title": generated["title"].strip(), "excerpt": generated["excerpt"].strip(),
                "body": generated["body"].strip(), "source": item.get("source", "Fonte original"),
                "source_url": item["url"], "publisher_url": publisher_url,
                "link_status": "resolved" if publisher_url else "unavailable",
                "brief_status": generated.get("brief_status", "complete"),
                "published_at": item.get("published_at"),
                "generated_at": datetime.now(timezone.utc).isoformat()
            }
            if image_url:
                new_article["image_url"] = image_url
                if image_fallback:
                    new_article.update(image_fallback)
                else:
                    new_article["image_credit"] = item.get("source", "Fonte original")
            articles.insert(0, new_article)
            known.add(item["url"])
            added += 1
        except Exception as exc:
            print(f"Falha ao gerar '{item.get('title', '')}': {type(exc).__name__}: {exc}")
    # Backfill publisher URLs and images for existing articles. Cache the
    # resolved URL in JSON so each scheduled run does not query Google again.
    used_images = {
        article.get("image_url") for article in articles if article.get("image_url")
    }
    for article in articles:
        current = article.get("image_url")
        current_host = (urlparse(current).hostname or "").lower() if current else ""
        if (current and (current_host == "google.com"
                or current_host.endswith(".google.com")
                or current_host.endswith(".googleusercontent.com")
                or current_host.endswith(".gstatic.com"))):
            article.pop("image_url", None)
            article.pop("image_credit", None)
            current = None
        publisher_url = article.get("publisher_url")
        if not publisher_url:
            publisher_url = resolve_publisher_url(article.get("source_url"))
            if publisher_url:
                publisher_url = validate_publisher_url(publisher_url)
                if publisher_url:
                    article["publisher_url"] = publisher_url
                    article["link_status"] = "resolved"
                else:
                    article["link_status"] = "unavailable"
        elif not article.get("link_status"):
            checked_url = validate_publisher_url(publisher_url)
            article["link_status"] = "resolved" if checked_url else "unavailable"
            if checked_url:
                article["publisher_url"] = checked_url
        if not current and publisher_url:
            image_url = find_article_image(publisher_url)
            if image_url and image_url not in used_images:
                article["image_url"] = image_url
                article["image_credit"] = article.get("source", "Fonte original")
                article["image_origin"] = "Publisher"
                used_images.add(image_url)
                current = image_url
        # Retry once immediately after this fallback upgrade, then at most daily.
        # This invalidates old weekly checks without repeating the searches every 30 minutes.
        checked_at = article.get("image_fallback_checked_at")
        checked_version = article.get("image_fallback_version", 0)
        retry_due = checked_version < 2
        if not retry_due and checked_at:
            try:
                checked = datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
                retry_due = (datetime.now(timezone.utc) - checked).total_seconds() >= 86400
            except ValueError:
                retry_due = True
        if not current and retry_due:
            fallback = find_commons_image(article)
            if not fallback:
                fallback = find_openverse_image(article)
            article["image_fallback_checked_at"] = datetime.now(timezone.utc).isoformat()
            article["image_fallback_version"] = 2
            if fallback and fallback["image_url"] not in used_images:
                article.update(fallback)
                used_images.add(fallback["image_url"])
    articles = articles[:300]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(articles), "articles": articles}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print(f"Novas matérias: {added}; total no arquivo: {len(articles)}")

if __name__ == "__main__":
    main()
