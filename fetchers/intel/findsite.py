"""Find a company's own website from its name when no public record gives it.

Two ways, each checked against the candidate site itself before it is used:
  * search: ask Gemini, with Google Search turned on, for the company's
    official site (the role being hired for helps it pick the right company),
  * guess: try the domains a startup usually takes (potpie.ai, getpotpie.com,
    acme.co.in, ...).
A candidate is accepted only if its homepage loads, isn't a parked or for-sale
page, and names the company in its title or site name. When guessing turns up
more than one such site and none of them points to India, we don't guess.

The pure helpers (candidates, matching, domain extraction) need no network;
find_website() takes the fetch and search functions as arguments so tests can
stand in for them.
"""

from __future__ import annotations

import html as htmlmod
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .requests import SUFFIXES, usable_website

UA = "Mozilla/5.0 (compatible; startup-intel/0.1; open-source research project)"
TLDS = ["com", "ai", "in", "co.in", "io", "co", "app", "tech"]
PREFIXES = ["get", "try", "use"]

# Sites that talk about companies but are never a company's own website.
NOT_A_COMPANY_SITE = re.compile(
    r"(^|\.)(wikipedia\.org|wikidata\.org|crunchbase\.com|tracxn\.com|ycombinator\.com|github\.com|github\.io|"
    r"medium\.com|youtube\.com|x\.com|twitter\.com|facebook\.com|instagram\.com|angel\.co|zaubacorp\.com|"
    r"tofler\.in|inc42\.com|yourstory\.com|economictimes\.com|indiatimes\.com|techcrunch\.com|pitchbook\.com|"
    r"producthunt\.com|zoominfo\.com|apollo\.io|rocketreach\.co|craft\.co|owler\.com|ambitionbox\.com|"
    r"vertexaisearch\.cloud\.google\.com|google\.com|googleapis\.com|bing\.com|duckduckgo\.com|example\.com)$")
PARKED = re.compile(
    r"domain (name )?(is |may be )?for sale|buy this domain|this domain (has expired|is parked)|parked (free|domain)|"
    r"sedoparking|hugedomains|afternic|dan\.com/|domain-for-sale|future home of|coming soon to a domain", re.I)
INDIA = re.compile(r"\bindia\b|bengaluru|bangalore|mumbai|new delhi|gurugram|gurgaon|noida|pune|hyderabad|chennai|"
                   r"\+91[\s-]?\d|₹|\bpvt\.? ltd|private limited", re.I)
DOMAIN = re.compile(r"\b((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24})\b", re.I)


def _alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def brand(name: str) -> str:
    """'Potpie AI' -> 'potpie'; 'Acme Technologies Pvt Ltd' -> 'acme'. Drops legal suffixes and a trailing 'ai'."""
    s = re.sub(r"\([^)]*\)", " ", name.lower()).replace("&", " and ")
    s = re.sub(r"\.(com|in|io|ai|co)\b", "", s)
    s = _alnum(SUFFIXES.sub(" ", re.sub(r"[^a-z0-9 ]+", " ", s)))
    return s[:-2] if s.endswith("ai") and len(s) > 4 else s


def candidates(name: str) -> list[str]:
    """Domains a company with this name plausibly uses, most likely first."""
    b = brand(name)
    if len(b) < 3:
        return []
    full = _alnum(SUFFIXES.sub(" ", re.sub(r"[^a-z0-9 ]+", " ", name.lower())))   # keeps a trailing 'ai'
    words = [w for w in re.sub(r"[^a-z0-9 ]+", " ", SUFFIXES.sub(" ", name.lower())).split() if w]
    labels = [b] + ([full] if full != b and len(full) >= 3 else [])
    if len(words) > 1:
        labels.append("-".join(words))
    out = [f"{lab}.{t}" for lab in labels for t in TLDS]
    out += [f"{p}{b}.{t}" for p in PREFIXES for t in ("com", "ai")] + [f"{b}hq.com", f"{b}app.com"]
    seen, uniq = set(), []
    for d in out:
        if d not in seen:
            seen.add(d)
            uniq.append(d)
    return uniq


def page_brand_text(page: str) -> str:
    """The page's title, og:site_name, og:title and application-name, joined."""
    head = page[:300_000]
    bits = re.findall(r"<title[^>]*>(.*?)</title>", head, re.I | re.S)[:1]
    for prop in ("og:site_name", "og:title", "application-name", "twitter:title"):
        for tag in re.findall(r"<meta\b[^>]*>", head, re.I):
            if re.search(rf"""(?:property|name)\s*=\s*["']{re.escape(prop)}["']""", tag, re.I):
                m = re.search(r"""content\s*=\s*["']([^"']*)["']""", tag, re.I)
                if m:
                    bits.append(m.group(1))
    return htmlmod.unescape(" ".join(bits))


def _words(name: str) -> list[str]:
    s = re.sub(r"\([^)]*\)", " ", name.lower()).replace("&", " and ")
    words = re.sub(r"[^a-z0-9 ]+", " ", SUFFIXES.sub(" ", re.sub(r"\.(com|in|io|ai|co)\b", "", s))).split()
    return words[:-1] if len(words) > 1 and words[-1] == "ai" else words


def names_company(name: str, page: str) -> bool:
    """True if the homepage names the company in its title or site name, as a whole word
    ('Potpie | AI agents', 'PotPie'), not inside other words ('chicken pot pie')."""
    b, words = brand(name), _words(name)
    if len(b) < 3:
        return False
    tokens = re.findall(r"[a-z0-9]+", page_brand_text(page).lower())
    if b in tokens or b + "ai" in tokens:
        return True
    n = len(words)
    return n > 1 and any(tokens[i:i + n] == words for i in range(len(tokens) - n + 1))


def looks_parked(page: str) -> bool:
    return bool(PARKED.search(page[:200_000]))


def points_to_india(domain: str, page: str) -> bool:
    return domain.endswith(".in") or bool(INDIA.search(re.sub(r"<[^>]+>", " ", page[:500_000])))


def domains_in(text: str) -> list[str]:
    """Company-website domains mentioned in a piece of text, in order, without job sites or directories."""
    out = []
    for m in DOMAIN.finditer(text or ""):
        d = usable_website(m.group(1))
        if d and not NOT_A_COMPANY_SITE.search(d) and d not in out:
            out.append(d)
    return out


# ---- network ---------------------------------------------------------------

def fetch_home(domain: str, timeout: int = 8) -> tuple[str, str] | None:
    """(final domain after redirects, homepage HTML), or None if it doesn't load."""
    for url in (f"https://{domain}/", f"https://www.{domain}/"):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                final = usable_website(r.geturl()) or domain
                return final, r.read(1_000_000).decode("utf-8", "replace")
        except (urllib.error.URLError, OSError, ValueError):
            continue
    return None


def check(name: str, domain: str, fetch: Callable[[str], tuple[str, str] | None]) -> tuple[str, bool] | None:
    """(the site's own domain, points to India) if this domain is the company's live website, else None."""
    got = fetch(domain)
    if not got:
        return None
    final, page = got
    final = usable_website(final) or domain
    if NOT_A_COMPANY_SITE.search(final) or looks_parked(page) or not names_company(name, page):
        return None
    return final, points_to_india(final, page)


def by_search(name: str, role: str | None, search: Callable[[str], str] | None,
              fetch: Callable[[str], tuple[str, str] | None]) -> str:
    if not search:
        return ""
    hiring = f', which is hiring for "{role}"' if role else ""
    prompt = (f'What is the official website of the company "{name}"{hiring}? It is most likely a startup with a team '
              "in India. Search the web. Reply with only the domain of its own website (like example.com) on the first "
              "line, or NONE if you can't tell which company it is. Never give a job site, LinkedIn, Crunchbase, a news "
              "article or a directory.")
    try:
        text = search(prompt)
    except Exception as e:  # noqa: BLE001
        print(f"web search failed for {name}: {e}"[:300])
        return ""
    for d in domains_in(text)[:4]:
        ok = check(name, d, fetch)
        if ok:
            return ok[0]
    return ""


def by_guess(name: str, fetch: Callable[[str], tuple[str, str] | None]) -> str:
    doms = candidates(name)
    if not doms:
        return ""
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda d: check(name, d, fetch), doms))
    found: dict[str, bool] = {}
    for r in results:
        if r:
            found[r[0]] = found.get(r[0], False) or r[1]
    if len(found) == 1:
        return next(iter(found))
    india = [d for d, yes in found.items() if yes]
    return india[0] if len(india) == 1 else ""   # several sites by that name: don't guess


def find_website(name: str, role: str | None = None, search: Callable[[str], str] | None = None,
                 fetch: Callable[[str], tuple[str, str] | None] = fetch_home) -> tuple[str, str]:
    """(domain, how) where how is 'search' or 'guess'; ('', '') if neither finds a site we can confirm."""
    d = by_search(name, role, search, fetch)
    if d:
        return d, "search"
    d = by_guess(name, fetch)
    return (d, "guess") if d else ("", "")
