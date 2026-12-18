"""Discovery sources for Indian startups beyond the well-known names.

Every source here is free and public, and allowed by docs/trust-model.md:
  * Y Combinator's company directory (open dataset at github.com/yc-oss/api),
  * accelerator and early-stage fund portfolio pages, where the investor itself
    lists the companies it backed, with a link to each company's website,
  * the Bangalore Startup Map (bangalorestartupmap.com), a curated directory of
    Bengaluru startups that also counts each company's open roles by field,
  * Entrackr and Inc42 headlines about small funding rounds, read through Google
    News RSS (funding_news.py), with each website found and checked by rules.
No LinkedIn, Naukri, Crunchbase, Tracxn or Wellfound pages are read.

The parsers are pure functions (tested in tests/test_discovery.py); fetch()
is the only network call. A source only proposes a name and a website: the
probe then visits that website to confirm it and find its careers page.
"""

from __future__ import annotations

import html as htmllib
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.requests import base_domain, usable_website  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import funding_news  # noqa: E402

UA = "startup-intel/0.1 (open-source research project)"
# The `source` values of rows written by expansion/finalize.py (everything else came from here).
EXISTING_SOURCES = {"seed list", "public knowledge; website checked by probe"}
YC_URL = "https://yc-oss.github.io/api/companies/all.json"
ANTLER_URL = "https://www.antler.co/portfolio"
# One request for the whole map: the homepage embeds every company and its open roles.
# robots.txt allows it; /api/ is disallowed and never called.
BSM_URL = "https://www.bangalorestartupmap.com/"

# Early-stage Indian investors whose portfolio page lists company websites in plain HTML.
PORTFOLIOS = {
    "India Quotient": "https://www.indiaquotient.in/portfolio",
    "First Cheque": "https://www.firstcheque.vc/portfolio",
    "Axilor Ventures": "https://www.axilor.com/portfolio",
    "Prime Venture Partners": "https://www.primevp.in/portfolio",
    "LetsVenture": "https://www.letsventure.com/portfolio",
    "Huddle": "https://www.huddle.work/portfolio",
    "NSRCEL (IIM Bangalore)": "https://nsrcel.org/portfolio/",
}

CITY = [
    ("Bengaluru", r"bengaluru|bangalore"),
    ("Delhi NCR", r"gurugram|gurgaon|noida|new delhi|delhi"),
    ("Mumbai", r"mumbai|navi mumbai|thane"),
    ("Pune", r"pune"), ("Hyderabad", r"hyderabad|secunderabad"), ("Chennai", r"chennai"),
    ("Kolkata", r"kolkata"), ("Ahmedabad", r"ahmedabad|gandhinagar"), ("Jaipur", r"jaipur"),
    ("Kochi", r"kochi|cochin"), ("Indore", r"indore"), ("Chandigarh", r"chandigarh|mohali"),
    ("Coimbatore", r"coimbatore"), ("Thiruvananthapuram", r"thiruvananthapuram|trivandrum"),
    ("Bhubaneswar", r"bhubaneswar"), ("Lucknow", r"lucknow"), ("Surat", r"surat"),
    ("Vadodara", r"vadodara"), ("Mysuru", r"mysuru|mysore"), ("Guwahati", r"guwahati"),
]

# Links on portfolio pages that are never a portfolio company.
NOISE = re.compile(
    r"(^|\.)(gov\.in|nic\.in|gmpg\.org|goo\.gl|typeform\.com|docsend\.com|zohopublic\.in|zohoexternal\.com|"
    r"cloudfront\.net|cloudinary\.com|supabase\.co|lvxventures\.com|trica\.co|almashines\.com|"
    r"indiatimes\.com|livemint\.com|techcrunch\.com|yourstory\.com|inc42\.com|"
    r"entrackr\.com|moneycontrol\.com|business-standard\.com|forbes\.com|forbesindia\.com|thehindu\.com|"
    r"vccircle\.com|tinyurl\.com|lnkd\.in|bit\.ly|linkedin\.com|twitter\.com|x\.com|facebook\.com|"
    r"instagram\.com|youtube\.com|youtu\.be|medium\.com|github\.com|google\.com|apple\.com|"
    r"wa\.me|whatsapp\.com|t\.me|crunchbase\.com|tracxn\.com|wellfound\.com|angel\.co|notion\.site|"
    r"calendly\.com|webflow\.com|webflow\.io|wordpress\.com|wordpress\.org|w3\.org|schema\.org|"
    r"website-files\.com|framer\.com|framer\.website|wix\.com|squarespace\.com|hubspot\.com|"
    r"amazonaws\.com|substack\.com|spotify\.com|bitly\.com|forms\.gle|"
    r"peppersquare\.com|pixelesq\.com|everything\.design)$", re.I)
GENERIC = re.compile(r"^(visit|website|visit website|read more|learn more|know more|view|more|link|"
                     r"open|go|explore|→|↗|>|arrow|logo|image|icon)\b", re.I)

YC_SECTOR = {"Fintech": "fintech", "Education": "edtech", "Healthcare": "healthtech", "B2B": "saas",
             "Consumer": "consumer", "Industrials": "industrial", "Real Estate and Construction": "proptech",
             "Government": "govtech"}
ANTLER_SECTOR = [("fintech", r"fintech|financial"), ("healthtech", r"health"), ("edtech", r"educat|edtech"),
                 ("ai", r"\bai\b|artificial|machine"), ("saas", r"saas|enterprise|software"),
                 ("climate", r"climate|energy|sustainab"), ("d2c", r"consumer|commerce|retail"),
                 ("logistics", r"logistic|mobility|supply"), ("agritech", r"agri|food")]


def fetch(url: str, timeout: int = 90) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(60_000_000).decode("utf-8", "replace")


def city_of(text: str) -> str:
    """The Indian city named most often in the text (the earlier one in CITY on a tie)."""
    best, n = "", 0
    low = (text or "").lower()
    for city, pat in CITY:
        k = len(re.findall(rf"\b(?:{pat})\b", low))
        if k > n:
            best, n = city, k
    return best


def _text(s: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", s)).split()).strip()


# ---- Y Combinator ---------------------------------------------------------

def parse_yc(companies: list[dict]) -> list[dict]:
    """Active YC companies with a location in India."""
    out = []
    for c in companies:
        india = "India" in (c.get("regions") or []) or "India" in (c.get("all_locations") or "")
        site = usable_website(urllib.parse.urlparse(c.get("website") or "").netloc or c.get("website") or "")
        if not india or (c.get("status") or "").lower() != "active" or not site or c.get("nonprofit"):
            continue
        locs = [x.strip() for x in (c.get("all_locations") or "").split(";")]
        india_locs = [x for x in locs if "India" in x] or locs
        out.append({"name": c["name"].strip(), "website": site, "city": city_of(india_locs[0]),
                    "sector": YC_SECTOR.get(c.get("industry") or "", ""),
                    "source": f"Y Combinator ({c.get('batch') or 'batch unknown'})",
                    "source_url": c.get("url") or "https://www.ycombinator.com/companies",
                    # YC's own job board, where the company posts its openings (when it says it's hiring).
                    "yc_jobs": f"{c['url']}/jobs" if c.get("isHiring") and c.get("url") else ""})
    return out


# ---- Antler ---------------------------------------------------------------

ANTLER_CARD = re.compile(r"<article\b([^>]*\bdata-filter-country=[^>]*)>(.*?)</article>", re.S)


def parse_antler(page: str) -> list[dict]:
    """Antler's global portfolio page: one <article> per company, with its country as a data attribute."""
    out = []
    for attrs, body in ANTLER_CARD.findall(page):
        a = dict(re.findall(r'(data-[\w-]+)="([^"]*)"', attrs))
        if "india" not in a.get("data-filter-country", "").lower():
            continue
        href = re.search(r'href="(https?://[^"]+)"', body)
        site = usable_website(href.group(1)) if href else ""
        name = htmllib.unescape(a.get("data-ph-capture-attribute-company", "")).strip()
        if not site or not name:
            continue
        sectors = htmllib.unescape(a.get("data-filter-sectors", "")).lower()
        sector = next((s for s, p in ANTLER_SECTOR if re.search(p, sectors)), "")
        out.append({"name": name, "website": site, "city": "", "sector": sector,
                    "source": "Antler portfolio (India)", "source_url": ANTLER_URL})
    return out


# ---- Fund portfolio pages -------------------------------------------------

LINK = re.compile(r"<a\b([^>]*?\bhref\s*=\s*[\"'](https?://[^\"'\s>]+)[\"'][^>]*)>(.*?)</a>", re.S | re.I)


INVISIBLE = re.compile(r'<(div|span|p)\b[^>]*class="[^"]*w-condition-invisible[^"]*"[^>]*>', re.I)
EXITED = re.compile(r'class="[^"]*(?:exit|tag|status)[^"]*"[^>]*>\s*(?:<[^>]+>\s*)*(acquired|exited|closed|shut ?down)\b', re.I)
HEADING = re.compile(r'<(h[1-6])\b[^>]*>(.*?)</\1>|class="[^"]*\bname\b[^"]*"[^>]*>([^<]+)(?=<)', re.S | re.I)


def _drop_invisible(page: str) -> str:
    """Remove elements Webflow hides (class w-condition-invisible), nested tags included."""
    out, pos = [], 0
    for m in INVISIBLE.finditer(page):
        if m.start() < pos:
            continue
        tag, depth, i = m.group(1), 1, m.end()
        tags = re.compile(rf"<(/?){tag}\b[^>]*>", re.I)
        while depth:
            t = tags.search(page, i)
            if not t:
                i = len(page)
                break
            depth += -1 if t.group(1) else 1
            i = t.end()
        out.append(page[pos:m.start()])
        pos = i
    out.append(page[pos:])
    return " ".join(out)


def _clean(name: str) -> str:
    return " ".join(htmllib.unescape(name).replace("*", " ").split()).strip(" -|")


def _usable(name: str) -> bool:
    return bool(name) and not GENERIC.match(name) and len(name) <= 40


def _anchor_name(attrs: str, inner: str) -> str:
    """Company name from a portfolio link: aria-label, title, a heading or name element, logo alt, or its text."""
    for pat in (r'aria-label\s*=\s*"([^"]+)"', r'\btitle\s*=\s*"([^"]+)"'):
        m = re.search(pat, attrs, re.I)
        if m and _usable(_clean(m.group(1))):
            return _clean(m.group(1))
    alts = [re.sub(r"[\s_-]*(logo|image|icon)\s*$", "", _clean(a), flags=re.I)
            for a in re.findall(r'alt\s*=\s*"([^"]*)"', inner, re.I)]
    alts = [a for a in alts if _usable(a)]
    for m in HEADING.finditer(inner):
        h = _clean(_text(m.group(2) or m.group(3) or ""))
        if _usable(h):
            # 'LOCOFAST' in the heading, 'Locofast logo' on the image: prefer the image's casing.
            same = [a for a in alts if a.lower() == h.lower()]
            return same[0] if same and h.isupper() else h
    if alts:
        return alts[0]
    t = _clean(_text(inner))
    return t if _usable(t) else ""


def parse_portfolio(page: str, fund: str, page_url: str) -> list[dict]:
    """Company homepages linked from a fund's portfolio page.

    Keeps only links to a site's homepage (no path), on another domain than the
    fund's, and not a social, news or tooling site. Skips companies the page tags
    as acquired, exited or closed (Webflow hides the tags that don't apply, so
    hidden elements are removed first). The name comes from the link; when the
    page gives none the probe reads it from the company's own homepage."""
    own = base_domain(page_url)
    page = _drop_invisible(page)
    links = list(LINK.finditer(page))
    seen: dict[str, dict] = {}
    exited: set[str] = set()
    for i, m in enumerate(links):
        attrs, href, inner = m.groups()
        u = urllib.parse.urlparse(htmllib.unescape(href))
        if u.path not in ("", "/") or "@" in u.netloc:
            continue
        site = usable_website(u.netloc)
        if not site or site == own or NOISE.search(site) or NOISE.search(u.netloc.lower()):
            continue
        # The company's card: the link plus what follows it, up to the next link (bounded).
        end = links[i + 1].start() if i + 1 < len(links) else len(page)
        card = inner + page[m.end(): min(end, m.end() + 3000)]
        if EXITED.search(card):
            exited.add(site)
        name = _anchor_name(attrs, inner)
        row = seen.setdefault(site, {"name": "", "website": site, "city": "", "sector": "",
                                     "source": f"{fund} portfolio", "source_url": page_url})
        row["name"] = row["name"] or name
    return [r for s, r in seen.items() if s not in exited]


# ---- Bangalore Startup Map ------------------------------------------------

BSM_SECTOR = {"SaaS": "saas", "Fintech": "fintech", "AI": "ai", "Consumer": "consumer", "D2C": "d2c",
              "Deeptech": "deeptech", "Edtech": "edtech", "Healthtech": "healthtech",
              "Logistics": "logistics", "Gaming": "gaming"}
# Listed on the map, but not startups: listed companies, acquired ones, and big companies' Indian offices.
BSM_SKIP_STAGES = {"Public", "Acquired"}
BSM_SKIP_TAGS = {"gcc", "captive centre", "captive center"}
BSM_TRACKS = {"engineering": "engineering", "data_ai": "data & AI", "product": "product", "design": "design"}
RSC_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def _rsc_payload(page: str) -> str:
    """The data a Next.js page streams into its HTML (self.__next_f chunks), decoded and joined."""
    return "".join(json.loads(f'"{m}"') for m in RSC_CHUNK.findall(page))


def _json_at(text: str, i: int):
    try:
        return json.JSONDecoder().raw_decode(text, i)[0]
    except ValueError:
        return None


def bsm_roles(roles: list[dict]) -> tuple[int, int, str]:
    """(open roles, engineering roles, summary such as '12 open roles: 5 engineering, 2 data & AI')."""
    n = len(roles)
    eng = sum(1 for r in roles if r.get("track") == "engineering")
    parts = [f"{k} {label}" for t, label in BSM_TRACKS.items()
             if (k := sum(1 for r in roles if r.get("track") == t))]
    summary = f"{n} open role{'s' * (n != 1)}" + (f": {', '.join(parts)}" if parts else "") if n else ""
    return n, eng, summary


def parse_bsm(page: str) -> list[dict]:
    """Startups on the Bangalore Startup Map homepage, with their open-role counts by field.

    The page embeds each company as {"name", "slug", "kind", "stage", "sector", "tags",
    "area", "website", ...} and the open roles as "roles": {slug: [{"track", "seniority", ...}]}.
    Investors (kind "vc"), listed or acquired companies and big companies' captive
    centres are skipped. Companies hiring engineers come first."""
    data = _rsc_payload(page) or page
    roles: dict = {}
    m = re.search(r'"roles":\s*\{', data)
    if m:
        roles = _json_at(data, m.end() - 1) or {}
    out, seen = [], set()
    for m in re.finditer(r'\{"name":', data):
        c = _json_at(data, m.start())
        if not isinstance(c, dict) or "slug" not in c or "website" not in c or c["slug"] in seen:
            continue
        seen.add(c["slug"])
        tags = {str(t).lower() for t in c.get("tags") or []}
        if c.get("kind") != "startup" or c.get("stage") in BSM_SKIP_STAGES or tags & BSM_SKIP_TAGS:
            continue
        site = usable_website(urllib.parse.urlparse(c.get("website") or "").netloc or c.get("website") or "")
        name = (c.get("name") or "").strip()
        if not site or not name:
            continue
        n, eng, summary = bsm_roles(roles.get(c["slug"]) or [])
        out.append({"name": name, "website": site, "city": "Bengaluru",
                    "sector": BSM_SECTOR.get(c.get("sector") or "", ""),
                    "source": "Bangalore Startup Map",
                    "source_url": f"{BSM_URL}company/{c['slug']}",
                    "bsm_roles": n or "", "bsm_engineering_roles": eng or "", "bsm_hiring": summary})
    out.sort(key=lambda r: (-(r["bsm_engineering_roles"] or 0), -(r["bsm_roles"] or 0)))
    return out


def collect(log=print) -> list[dict]:
    """All sources; a source that fails is reported and skipped."""
    rows: list[dict] = []
    try:
        got = parse_yc(json.loads(fetch(YC_URL)))
        log(f"Y Combinator: {len(got)}")
        rows += got
    except Exception as e:  # noqa: BLE001
        log(f"Y Combinator unavailable: {e}")
    try:
        got = parse_bsm(fetch(BSM_URL))
        log(f"Bangalore Startup Map: {len(got)} ({sum(1 for r in got if r['bsm_engineering_roles'])} hiring engineers)")
        rows += got
    except Exception as e:  # noqa: BLE001
        log(f"Bangalore Startup Map unavailable: {e}")
    try:
        got = parse_antler(fetch(ANTLER_URL))
        log(f"Antler: {len(got)}")
        rows += got
    except Exception as e:  # noqa: BLE001
        log(f"Antler unavailable: {e}")
    for fund, url in PORTFOLIOS.items():
        try:
            got = parse_portfolio(fetch(url), fund, url)
            log(f"{fund}: {len(got)}")
            rows += got
        except Exception as e:  # noqa: BLE001
            log(f"{fund} unavailable: {e}")
    # Last: a funding headline names the company, but its website is our own guess.
    try:
        rows += funding_news.collect(log)
    except Exception as e:  # noqa: BLE001
        log(f"Funding news unavailable: {e}")
    return rows
