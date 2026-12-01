"""Company facts from English Wikipedia infoboxes.

An article is used only if its infobox website matches the company's own
domain, so a namesake article can't be picked up. Values are copied from
the infobox line, which is kept as the quote. Wikipedia is a third party,
so everything from it is labelled Reported and links to the article.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request

API = "https://en.wikipedia.org/w/api.php"
UA = "startup-intel/0.1 (https://github.com/ananthshiva/startup-intel; open-source research tool)"

FIELDS = {   # infobox parameter -> our field
    "founders": "wp_founder", "founder": "wp_founder",
    "num_employees": "wp_employees",
    "founded": "wp_founded",
    "revenue": "wp_revenue",
    "net_income": "wp_net_income",
    "key_people": "wp_key_people",
}


def api(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001
            if i == 2:
                raise
            time.sleep(3 * (i + 1))
    return {}


def wikitext(title: str) -> str | None:
    d = api({"action": "parse", "page": title, "prop": "wikitext", "redirects": 1})
    return (d.get("parse") or {}).get("wikitext")


def title_from_wikidata(qid: str) -> str | None:
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "wbgetentities", "ids": qid, "props": "sitelinks", "sitefilter": "enwiki", "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        ent = json.loads(r.read()).get("entities", {}).get(qid, {})
    return ((ent.get("sitelinks") or {}).get("enwiki") or {}).get("title")


def search_titles(name: str) -> list[str]:
    d = api({"action": "query", "list": "search", "srsearch": f'"{name}" company', "srlimit": 5})
    return [h["title"] for h in (d.get("query") or {}).get("search", [])]


def infobox(text: str) -> dict[str, str]:
    """Raw infobox parameters (name -> raw wikitext value)."""
    m = re.search(r"\{\{\s*Infobox[^|]*", text, re.I)
    if not m:
        return {}
    # Walk braces to find the end of the infobox.
    i, depth = m.start(), 0
    while i < len(text):
        if text.startswith("{{", i):
            depth += 1
            i += 2
        elif text.startswith("}}", i):
            depth -= 1
            i += 2
            if depth == 0:
                break
        else:
            i += 1
    body = text[m.end():i - 2]
    params, cur, depth, buf = {}, None, 0, ""
    for part in re.split(r"(\{\{|\}\}|\[\[|\]\]|\|)", body):
        if part in ("{{", "[["):
            depth += 1
        elif part in ("}}", "]]"):
            depth -= 1
        if part == "|" and depth == 0:
            if cur is not None:
                params[cur[0]] = cur[1] + buf
            cur, buf = None, ""
            continue
        if cur is None and "=" in part and depth == 0:
            k, v = part.split("=", 1)
            cur = (k.strip().lower(), v)
            continue
        if cur is not None:
            buf += part
    if cur is not None:
        params[cur[0]] = cur[1] + buf
    return {k: v for k, v in params.items() if v.strip()}


def clean(raw: str) -> str:
    """Wikitext -> plain text: drop refs and comments, unwrap links and lists."""
    t = re.sub(r"(?is)<ref[^>]*/>|<ref[^>]*>.*?</ref>|<!--.*?-->", "", raw)
    t = re.sub(r"\{\{\s*(?:efn|refn|sfn|cite)[^{}]*\}\}", "", t, flags=re.I)
    t = re.sub(r"\{\{\s*(?:start date and age|start date|birth date)\|(\d{4})[^{}]*\}\}", r"\1", t, flags=re.I)
    t = re.sub(r"\{\{\s*(?:INR|US\$|USD|₹)\s*\}\}", lambda m: {"inr": "₹"}.get(m.group(0).strip("{} ").lower(), "US$"), t, flags=re.I)
    t = re.sub(r"\{\{\s*(?:increase|decrease|steady|gain|loss)\s*\}\}", "", t, flags=re.I)
    t = re.sub(r"\{\{\s*(?:URL|url)\|([^|}]+)[^}]*\}\}", r"\1", t)
    # List templates: {{ubl|A|B}}, {{plainlist| * A * B}}, {{hlist|A|B}}
    t = re.sub(r"\{\{\s*(?:ubl|unbulleted list|hlist|flatlist|plainlist|plain list)\s*\|", "", t, flags=re.I)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = t.replace("}}", "").replace("{{", "")
    t = re.sub(r"<br\s*/?>|\n\s*\*", "; ", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s*\|\s*", "; ", t)
    t = re.sub(r"'{2,}", "", t)
    t = re.sub(r"[ \t\n]+", " ", t)
    t = re.sub(r"(;\s*)+", "; ", t).strip(" ;*")
    return t


def website_matches(box: dict[str, str], domain: str) -> bool:
    site = clean(box.get("website", "") + " " + box.get("url", "")).lower()
    d = domain.lower().removeprefix("www.")
    return bool(re.search(rf"(^|[/.\s]){re.escape(d)}(\b|/|$)", site))


def find_article(name: str, domain: str, qid: str | None) -> tuple[str, dict] | None:
    # 1. The article linked from the Wikidata item, which we already matched by
    #    official website. Many infoboxes show the site via {{Official URL}},
    #    which reads it from that same Wikidata item, so no second check is needed.
    linked = None
    if qid:
        try:
            linked = title_from_wikidata(qid)
        except Exception:  # noqa: BLE001
            linked = None
    if linked:
        box = infobox(wikitext(linked) or "")
        if box and (website_matches(box, domain) or uses_wikidata_website(box)):
            return linked, box
    # 2. Otherwise search by name, and accept only an infobox that names this domain.
    #    If the infobox fills its website from Wikidata, check that the article's
    #    own Wikidata item lists this domain as its official website.
    for t in [t for t in search_titles(name) if t != linked][:5]:
        box = infobox(wikitext(t) or "")
        if box and website_matches(box, domain):
            return t, box
        if box and uses_wikidata_website(box) and item_has_website(article_item(t), domain):
            return t, box
        time.sleep(0.5)
    return None


def article_item(title: str) -> str | None:
    d = api({"action": "query", "prop": "pageprops", "titles": title, "redirects": 1})
    pages = (d.get("query") or {}).get("pages") or []
    return (pages[0].get("pageprops") or {}).get("wikibase_item") if pages else None


def item_has_website(qid: str | None, domain: str) -> bool:
    if not qid:
        return False
    from .wikidata import site_variants, sparql
    rows = sparql(f"SELECT ?s WHERE {{ VALUES ?s {{ {' '.join(site_variants(domain))} }} wd:{qid} wdt:P856 ?s }}")
    return bool(rows)


def uses_wikidata_website(box: dict[str, str]) -> bool:
    """True when the website field is filled from Wikidata, or left empty."""
    raw = (box.get("website", "") + box.get("url", "")).strip().lower()
    return not raw or "official url" in raw or "official website" in raw or "url|wikidata" in raw


def facts(box: dict[str, str]) -> list[tuple[str, str, str]]:
    """[(field, value, quote)] from the infobox. Founders split into one per person."""
    out = []
    year = clean(box.get("num_employees_year", ""))
    for param, field in FIELDS.items():
        if param not in box:
            continue
        text = clean(box[param])
        if not text:
            continue
        quote = f"{param} = {text}"
        if field == "wp_founder":
            for person in re.split(r";|,| and ", text):
                person = re.sub(r"\(.*?\)", "", person).strip()
                if 2 < len(person) < 60 and not re.search(r"\d", person):
                    out.append((field, person, quote))
        elif field == "wp_employees":
            value = text + (f" ({year})" if year and year not in text else "")
            out.append((field, value, quote + (f"; num_employees_year = {year}" if year and year not in text else "")))
        elif field == "wp_founded":
            m = re.search(r"\b(19|20)\d{2}\b", text)
            if m:
                out.append((field, m.group(0), quote))
        else:
            out.append((field, text[:200], quote[:240]))
    return out
