"""Fetch a company's own pages and reduce them to readable text."""

from __future__ import annotations

import html
import re
import time
import urllib.request

UA = "Mozilla/5.0 (compatible; startup-intel/0.1; +https://github.com/ananthshiva/startup-intel)"
PATHS = ["", "/about", "/about-us", "/company", "/customers"]


def page_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg|template)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<!--.*?-->", " ", raw)
    # Keep the meta description: often the clearest one-line statement of what a company does.
    metas = re.findall(r'(?is)<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]*content=["\']([^"\']+)', raw)
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|section|header|footer|tr)>", "\n", raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape("\n".join(metas) + "\n" + text)
    text = re.sub(r"[ \t ]+", " ", text)
    lines = [l.strip() for l in text.split("\n")]
    out, seen = [], set()
    for l in lines:
        if len(l) > 2 and l not in seen:   # drop repeated nav/footer lines
            seen.add(l)
            out.append(l)
    return "\n".join(out)


def fetch_company_pages(website: str, max_chars: int = 30000) -> list[tuple[str, str]]:
    """Return [(url, text)] for the homepage and a few About-style pages."""
    base = "https://" + website.strip().strip("/")
    pages = []
    for p in PATHS:
        url = base + p
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                if r.status != 200 or "html" not in r.headers.get("Content-Type", ""):
                    continue
                final = r.geturl()
                body = r.read(3_000_000).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        finally:
            time.sleep(1)
        if any(final == u for u, _ in pages):
            continue                        # /about redirected to a page we already have
        text = page_text(body)
        if len(text) > 200:
            pages.append((final, text[:max_chars]))
    return pages


META_DESC = r'(?is)<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]*content=["\']([^"\']+)'


def homepage_description(website: str) -> tuple[str, str] | None:
    """(url, text) of the homepage's own meta description, the company's one-line
    statement of what it does. One request, no model: used to give every company
    a sourced 'what it sells' line before (or without) a full AI profile."""
    url = "https://" + website.strip().strip("/")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        if r.status != 200 or "html" not in r.headers.get("Content-Type", ""):
            return None
        final, body = r.geturl(), r.read(1_000_000).decode("utf-8", "replace")
    for m in re.findall(META_DESC, body):
        text = re.sub(r"\s+", " ", html.unescape(m)).strip()
        if 40 <= len(text) <= 400:          # skip empty, "Home" and keyword-stuffed tags
            return final, text
    return None
