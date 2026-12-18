"""Facts a company states about itself on its own site, read by rules, no model.

Three kinds, each quoted from the page it was read on:

* Legal identity. Indian companies must print their Corporate Identity Number
  (CIN) on their website (Companies Act 2013, s.12(3)(c) and Rule 26), usually
  in the footer, privacy policy or terms. A CIN is a checkable ID: it encodes
  listed/unlisted, the state of registration, the year of incorporation and the
  kind of company, and it ties the brand to one entity in the MCA registry. The
  legal name is taken from the same line as the CIN, or from a copyright line.
* Structured data. Many sites describe themselves in schema.org JSON-LD for
  search engines: founding date, founders, employee count, legal name.
* Profile links. The LinkedIn, X, Crunchbase, GitHub and app store pages the
  company links to itself. We store the link, never what is behind it.

Everything here is the company's own statement, so it is labelled Verified.
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

from .claims import Claim, ClaimRejected, check_claim
from .pages import UA, page_text

SOURCE = "Company website"

# ---------------------------------------------------------------- CIN

STATES = {
    "AN": "Andaman and Nicobar Islands", "AP": "Andhra Pradesh", "AR": "Arunachal Pradesh", "AS": "Assam",
    "BR": "Bihar", "CH": "Chandigarh", "CT": "Chhattisgarh", "CG": "Chhattisgarh", "DD": "Daman and Diu",
    "DL": "Delhi", "DN": "Dadra and Nagar Haveli", "GA": "Goa", "GJ": "Gujarat", "HP": "Himachal Pradesh",
    "HR": "Haryana", "JH": "Jharkhand", "JK": "Jammu and Kashmir", "KA": "Karnataka", "KL": "Kerala",
    "LA": "Ladakh", "LD": "Lakshadweep", "MH": "Maharashtra", "ML": "Meghalaya", "MN": "Manipur",
    "MP": "Madhya Pradesh", "MZ": "Mizoram", "NL": "Nagaland", "OR": "Odisha", "OD": "Odisha", "PB": "Punjab",
    "PY": "Puducherry", "RJ": "Rajasthan", "SK": "Sikkim", "TG": "Telangana", "TS": "Telangana",
    "TN": "Tamil Nadu", "TR": "Tripura", "UP": "Uttar Pradesh", "UR": "Uttarakhand", "UK": "Uttarakhand",
    "WB": "West Bengal",
}
CLASSES = {
    "PTC": "private limited company", "PLC": "public limited company", "OPC": "one-person company",
    "FTC": "private subsidiary of a foreign company", "FLC": "public subsidiary of a foreign company",
    "NPL": "not-for-profit (Section 8) company", "GOI": "central government company",
    "SGC": "state government company", "GAP": "private company limited by guarantee",
    "GAT": "public company limited by guarantee", "ULL": "unlimited public company",
    "ULT": "unlimited private company",
}
CIN_RE = re.compile(r"(?<![A-Z0-9])([LU])(\d{5})([A-Z]{2})(\d{4})([A-Z]{3})(\d{6})(?![A-Z0-9])")


@dataclass
class Cin:
    cin: str
    listed: bool
    state: str
    year: int
    kind: str

    def describe(self) -> str:
        return f"{self.kind}, {'listed' if self.listed else 'unlisted'}, registered in {self.state} in {self.year}"


def decode_cin(cin: str) -> Cin | None:
    """The parts of a CIN, or None if it isn't a well-formed one."""
    m = CIN_RE.fullmatch(cin.strip().upper())
    if not m:
        return None
    listing, _industry, state, year, cls, _reg = m.groups()
    y = int(year)
    if state not in STATES or cls not in CLASSES or not 1850 <= y <= date.today().year:
        return None
    return Cin(m.group(0), listing == "L", STATES[state], y, CLASSES[cls])


def line_with(text: str, needle: str, width: int = 300) -> str:
    """The line of `text` containing `needle`, cut to about `width` characters around it."""
    for line in text.split("\n"):
        i = line.find(needle)
        if i >= 0:
            start = max(0, i - width // 2)
            return line[start:start + width].strip()
    return needle


# A legal entity name: up to eight capitalised words ending in Private Limited, Pvt Ltd, Limited or LLP.
_WORD = r"[A-Z][\w&'.-]*"
ENTITY_RE = re.compile(
    rf"({_WORD}(?:\s+(?:{_WORD}|\(India\)|&|and|of)){{0,7}}?\s+"
    r"(?:Private\s+Limited|Pvt\.?\s*Ltd\.?|Pvt\.?\s+Limited|Private\s+Ltd\.?|Limited|Ltd\.?|LLP))(?![\w])")
_LEADING_NOISE = re.compile(r"^(?:(?:Copyright|All|Rights|Reserved|Powered|By|A|An|The|Product|Of|Owned|Operated|CIN|Name|Company|Registered|Office|Address|Brand|Is|And)\b\W*)+", re.I)


def entity_names(line: str) -> list[str]:
    out = []
    for m in ENTITY_RE.finditer(line):
        name = _LEADING_NOISE.sub("", m.group(1)).strip(" ,|-").lstrip(".")
        name = re.sub(r"\s+", " ", name)
        base = re.sub(r"(?i)\s*\b(?:private|pvt\.?|limited|ltd\.?|llp)\.?\s*$", "", name)
        base = re.sub(r"(?i)\s*\b(?:private|pvt\.?)\s*$", "", base)
        if base and not re.fullmatch(r"(?i)(?:private|pvt\.?|limited|ltd\.?|\W)*", base) and name not in out:
            out.append(name)
    return out


LEGAL_SUFFIX = re.compile(r"(?i)\b(?:private limited|pvt\.? ?ltd|limited|ltd|llp|inc|llc|corp(?:oration)?|gmbh|pte)\b\.?\s*$")
COPYRIGHT_RE = re.compile(r"(?:©|&copy;|\(c\)|copyright)", re.I)


def legal_name(text: str, cin_line: str | None) -> tuple[str, str] | None:
    """(name, quote): the entity named on the CIN's line, else on a copyright line."""
    if cin_line:
        names = entity_names(cin_line)
        if names:
            return names[0], cin_line
    for line in text.split("\n"):
        if COPYRIGHT_RE.search(line) and len(line) < 400:
            names = entity_names(line)
            if names:
                return names[0], line.strip()
    return None


# ---------------------------------------------------------------- JSON-LD

ORG_TYPES = {"Organization", "Corporation", "LocalBusiness", "OnlineBusiness", "OnlineStore", "NGO",
             "EducationalOrganization", "FinancialService", "MedicalOrganization", "SoftwareCompany"}
LD_RE = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')


def _nodes(data):
    if isinstance(data, list):
        for d in data:
            yield from _nodes(d)
    elif isinstance(data, dict):
        yield data
        if "@graph" in data:
            yield from _nodes(data["@graph"])


def _types(node: dict) -> set[str]:
    t = node.get("@type")
    return set(t) if isinstance(t, list) else {t} if isinstance(t, str) else set()


def _names(v) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return _names(v.get("name"))
    if isinstance(v, list):
        return [n for x in v for n in _names(x)]
    return []


def org_nodes(raw_html: str) -> list[dict]:
    out = []
    for block in LD_RE.findall(raw_html):
        try:
            data = json.loads(html.unescape(block.strip()))
        except Exception:  # noqa: BLE001
            continue
        out += [n for n in _nodes(data) if _types(n) & ORG_TYPES]
    return out


def ld_facts(node: dict) -> list[tuple[str, str, str]]:
    """(field, value, quote) from one Organization node. The quote is the
    property as written, e.g. 'foundingDate: 2015-03-01'."""
    out = []
    founded = node.get("foundingDate")
    if isinstance(founded, (str, int)):
        m = re.search(r"\b(1[89]\d\d|20\d\d)\b", str(founded))
        if m:
            out.append(("ld_founded", m.group(1), f"foundingDate: {founded}"))
    for person in _names(node.get("founder") or node.get("founders"))[:6]:
        person = re.sub(r"\s+", " ", person).strip()
        if 3 <= len(person) <= 60:
            out.append(("ld_founder", person, f"founder: {person}"))
    emp = node.get("numberOfEmployees")
    if isinstance(emp, dict):
        lo, hi, v = emp.get("minValue"), emp.get("maxValue"), emp.get("value")
        text = f"{lo}-{hi}" if lo and hi else str(v) if v else None
    else:
        text = str(emp) if isinstance(emp, (int, str)) and str(emp).strip() else None
    if text and re.search(r"\d", text):
        out.append(("ld_employees", f"{text} employees", f"numberOfEmployees: {text}"))
    ln = node.get("legalName")
    # Only a registered name: many sites put the brand in legalName.
    if isinstance(ln, str) and 3 <= len(ln.strip()) <= 120 and LEGAL_SUFFIX.search(ln):
        out.append(("ld_legal_name", ln.strip(), f"legalName: {ln.strip()}"))
    return out


# ---------------------------------------------------------------- profile links

PROFILE_PATTERNS = [
    ("LinkedIn", r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/[\w%.-]+"),
    ("X", r"https?://(?:www\.)?(?:twitter|x)\.com/(?!intent|share|home|search|i/)\w{2,30}"),
    ("Crunchbase", r"https?://(?:www\.)?crunchbase\.com/organization/[\w-]+"),
    ("GitHub", r"https?://(?:www\.)?github\.com/(?!features|about|login|sponsors)[\w-]+"),
    ("Google Play", r"https?://play\.google\.com/store/apps/(?:details|dev|developer)\?id=[\w.%+-]+"),
    ("App Store", r"https?://apps\.apple\.com/[\w/-]*?(?:app|developer)/[\w%-]+/id\d+"),
]


def profile_links(raw_html: str) -> list[tuple[str, str]]:
    """(site, url) for profiles the page links to, one per site (the first)."""
    hrefs = [html.unescape(h) for h in re.findall(r'(?is)href=["\']([^"\']+)["\']', raw_html)]
    out = []
    for site, pat in PROFILE_PATTERNS:
        for h in hrefs:
            m = re.match(pat, h, re.I)
            if m:
                out.append((site, m.group(0).rstrip("/.")))
                break
    return out


# ---------------------------------------------------------------- pages

# Footer pages are where the CIN usually is; then About-style pages for the rest.
LINK_KEYWORDS = [
    ("privacy", 0), ("terms", 0), ("legal", 0), ("grievance", 0), ("disclosure", 0), ("policy", 1),
    ("contact", 1), ("imprint", 1), ("about", 2), ("company", 2), ("team", 3), ("leadership", 3),
    ("investor", 3), ("press", 4), ("media", 4), ("newsroom", 4),
]
FALLBACK_PATHS = ["/privacy-policy", "/privacy", "/terms", "/about", "/contact"]


def same_site(url: str, base_host: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    b = base_host.removeprefix("www.")
    return host == b or host.endswith("." + b)


def candidate_links(raw_html: str, base_url: str, limit: int = 7) -> list[str]:
    """Same-site links that look like footer or About pages, best first."""
    base_host = urllib.parse.urlsplit(base_url).hostname or ""
    found: dict[str, int] = {}
    for href, text in re.findall(r'(?is)<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', raw_html):
        url = urllib.parse.urljoin(base_url, html.unescape(href.strip()))
        if not url.startswith("http") or not same_site(url, base_host):
            continue
        if re.search(r"\.(?:pdf|png|jpe?g|svg|zip)$", url, re.I):
            continue
        hay = (urllib.parse.urlsplit(url).path + " " + re.sub(r"<[^>]+>", " ", text)).lower()
        ranks = [r for k, r in LINK_KEYWORDS if k in hay]
        if ranks:
            url = url.split("?")[0].rstrip("/")
            found[url] = min(found.get(url, 99), min(ranks))
    return sorted(found, key=lambda u: (found[u], len(u)))[:limit]


def fetch(url: str, timeout: int = 20) -> tuple[str, str] | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200 or "html" not in r.headers.get("Content-Type", ""):
                return None
            return r.geturl(), r.read(3_000_000).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None


def fetch_site(website: str, fetcher=fetch, pause: float = 0.5) -> list[tuple[str, str]]:
    """[(url, raw html)] for the homepage and the footer/About pages it links to."""
    base = "https://" + website.strip().strip("/")
    home = fetcher(base)
    if not home:
        return []
    pages = [home]
    links = candidate_links(home[1], home[0])
    if not any(k in " ".join(links) for k in ("privacy", "terms", "legal")):
        links += [base + p for p in FALLBACK_PATHS if base + p not in links]
    seen = {home[0].rstrip("/")}
    for url in links[:9]:
        if url.rstrip("/") in seen:
            continue
        time.sleep(pause)
        got = fetcher(url)
        if got and got[0].rstrip("/") not in seen:
            seen.add(got[0].rstrip("/"))
            pages.append(got)
    return pages


def raw_snippets(raw: str, pattern: re.Pattern, width: int = 300) -> list[str]:
    """Readable text around each match of `pattern` anywhere in the raw page,
    script data included (JSON escapes and tags removed)."""
    flat = raw.replace("\\u003c", "<").replace("\\u003e", ">").replace("\\u0026", "&").replace('\\"', '"')
    flat = html.unescape(flat)
    out = []
    for m in pattern.finditer(flat):
        chunk = flat[max(0, m.start() - width): m.end() + width]
        chunk = re.sub(r"<[^>]+>", " ", chunk)
        chunk = re.sub(r'\\n|["{}\[\]\\]', " ", chunk)
        out.append(re.sub(r"\s+", " ", chunk).strip())
    return out


# ---------------------------------------------------------------- claims

FIELDS = ("cin", "legal_name", "ld_founded", "ld_founder", "ld_employees", "ld_legal_name", "profile_link")


def site_claims(slug: str, name: str, pages: list[tuple[str, str]]) -> tuple[list[Claim], list[str], dict[str, str]]:
    """Checked claims from the raw pages, the reasons any were dropped, and
    {url: text} of the text each claim was checked against (to hash and store)."""
    claims: list[Claim] = []
    rejected: list[str] = []
    texts: dict[str, str] = {}
    have: set[tuple[str, str]] = set()
    sites: set[str] = set()

    def add(field: str, value: str, quote: str, url: str, source_text: str, method: str) -> None:
        key = (field, value.lower())
        if key in have:
            return
        c = Claim(company=slug, field=field, value=value, label="verified", extraction_method=method,
                  source_url=url, source_name=SOURCE, quote=quote)
        try:
            check_claim(c, source_text, subject=name)
        except ClaimRejected as e:
            rejected.append(f"{field} {value!r}: {e}")
            return
        have.add(key)
        claims.append(c)
        texts.setdefault(url, source_text)

    for url, raw in pages:
        text = page_text(raw)
        cin_line = None
        for m in CIN_RE.finditer(text):
            c = decode_cin(m.group(0))
            if c and not any(x.field == "cin" for x in claims):
                cin_line = line_with(text, c.cin)
                add("cin", c.cin, cin_line, url, text, "rule:cin")
        if cin_line is None and not any(x.field == "cin" for x in claims):
            # Sites built with JavaScript often carry their footer only inside script data.
            for snippet in raw_snippets(raw, CIN_RE):
                c = decode_cin(CIN_RE.search(snippet).group(0))
                if c:
                    cin_line = snippet
                    add("cin", c.cin, snippet, url, snippet, "rule:cin")
                    if not any(x.field == "legal_name" for x in claims):
                        found = legal_name(snippet, snippet)
                        if found:
                            add("legal_name", found[0], found[1], url, snippet, "rule:cin-line")
                    break
        if not any(x.field == "legal_name" for x in claims):
            found = legal_name(text, cin_line)
            if found:
                add("legal_name", found[0], found[1], url, text, "rule:cin-line" if found[1] == cin_line else "rule:copyright")
        for node in org_nodes(raw):
            facts = ld_facts(node)
            ld_text = "\n".join(q for _, _, q in facts)
            for field, value, quote in facts:
                add(field, value, quote, url, ld_text, "json-ld")
        for site, link in profile_links(raw):
            if site not in sites:
                sites.add(site)
                add("profile_link", link, link, url, link, "rule:link")
    return claims, rejected, texts


def check_consistency(claims: list[Claim]) -> list[str]:
    """Warnings when the CIN and the stated name or founding year disagree.
    They're kept, but logged, since either can be a parent company's."""
    by = {}
    for c in claims:
        by.setdefault(c.field, c.value)
    notes = []
    cin = decode_cin(by["cin"]) if "cin" in by else None
    name = by.get("legal_name") or by.get("ld_legal_name")
    if cin and name:
        private = bool(re.search(r"\b(?:private|pvt)\b", name, re.I))
        if cin.kind.startswith("private") != private and "LLP" not in name:
            notes.append(f"CIN says {cin.kind} but the name is {name!r}")
    if cin and "ld_founded" in by and abs(int(by["ld_founded"]) - cin.year) > 3:
        notes.append(f"incorporated {cin.year} but founded {by['ld_founded']}")
    return notes
