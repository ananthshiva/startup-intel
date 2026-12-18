"""Full news articles about a company, not just headlines.

Two sources, both the outlets' own public interfaces:

* Inc42's WordPress search (``/wp-json/wp/v2/posts?search=``): every Inc42 story
  that mentions a name, with its text, so a company's funding history can be read
  from articles going back years, one request per company.
* Full-text RSS feeds (YourStory, Inc42): each day's new stories, matched to the
  companies we track by name.

We keep only the article's opening paragraphs that name the company (the
"lead"), which is where an Indian startup story states the round, amount,
investors, founders and founding year; readers are sent to the article itself.

Namesakes: a company called River, October or Matters is named in plenty of
stories that aren't about it. When an article also uses the name as an ordinary
word (lower case) or the name is a month or weekday, the article must carry
independent evidence that it means this company: its website domain, its legal
name, or one of its founders' names.
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime

from .news import categorise, names_company

UA = "Mozilla/5.0 (compatible; startup-intel/0.1; +https://github.com/ananthshiva/startup-intel)"
INC42_SEARCH = "https://inc42.com/wp-json/wp/v2/posts"
FEEDS = {"YourStory": "https://yourstory.com/feed", "Inc42": "https://inc42.com/feed/"}
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"

MONTHS_DAYS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}


@dataclass
class Article:
    title: str
    url: str
    outlet: str
    published_at: datetime | None
    paragraphs: list[str]


@dataclass
class Match:
    article: Article
    lead: str
    category: str
    amount: str | None
    evidence: str | None      # how we know it's this company, when the name alone isn't enough


# ---------------------------------------------------------------- text

def paragraphs(raw_html: str) -> list[str]:
    raw = re.sub(r"(?is)<(script|style|figure|figcaption|table|blockquote)[^>]*>.*?</\1>", " ", raw_html)
    parts = re.split(r"(?i)</p>|<br\s*/?>|</h\d>|</li>", raw)
    out = []
    for p in parts:
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip()
        if len(t) > 40 and not re.match(r"(?i)(also read|read more|related|subscribe|follow us)\b", t):
            out.append(t)
    return out


def clean_title(t: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", t))).strip()


# ---------------------------------------------------------------- sources

def _get(url: str, timeout: int = 30, tries: int = 3) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(8_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 30 * (i + 1)
            time.sleep(min(wait, 120))      # the outlet asked us to slow down
    raise RuntimeError("unreachable")


def parse_inc42(payload: str) -> list[Article]:
    out = []
    for p in json.loads(payload):
        try:
            when = datetime.fromisoformat(p["date_gmt"] + "+00:00") if p.get("date_gmt") else None
        except ValueError:
            when = None
        out.append(Article(clean_title(p["title"]["rendered"]), p["link"], "Inc42", when,
                           paragraphs(p.get("content", {}).get("rendered", ""))))
    return out


def inc42_search(name: str, pages: int = 2, get=_get) -> list[Article]:
    """Inc42 stories that mention `name`, newest first (up to 50 a page)."""
    out = []
    for page in range(1, pages + 1):
        q = urllib.parse.urlencode({"search": name, "per_page": 50, "page": page, "orderby": "date",
                                    "_fields": "date_gmt,link,title,content"})
        try:
            batch = parse_inc42(get(f"{INC42_SEARCH}?{q}"))
        except urllib.error.HTTPError as e:
            if e.code == 400:     # past the last page
                break
            raise
        out += batch
        if len(batch) < 50:
            break
    return out


def parse_feed(xml_text: str, outlet: str) -> list[Article]:
    out = []
    for it in ET.fromstring(xml_text).iter("item"):
        try:
            when = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:  # noqa: BLE001
            when = None
        body = it.findtext(CONTENT) or it.findtext("description") or ""
        out.append(Article(clean_title(it.findtext("title") or ""), (it.findtext("link") or "").strip(), outlet, when,
                           paragraphs(body)))
    return out


def feed_articles(get=_get) -> list[Article]:
    out = []
    for outlet, url in FEEDS.items():
        try:
            out += parse_feed(get(url), outlet)
        except Exception as e:  # noqa: BLE001
            print(f"  feed {outlet} failed: {e}")
    return out


# ---------------------------------------------------------------- matching

def ambiguous(name: str, text: str) -> bool:
    """True when the name is also an ordinary word in this text, or a month or weekday."""
    if name in MONTHS_DAYS:
        return True
    low = name.lower()
    return low != name and bool(re.search(rf"(?<![\w-]){re.escape(low)}(?![\w-])", text))


def _base_legal(name: str) -> str:
    return re.sub(r"(?i)[\s,]*(private|pvt\.?|limited|ltd\.?|llp|inc\.?|llc)\b\.?", "", name).strip()


def evidence(text: str, website: str, legal_names: list[str], founders: list[str]) -> str | None:
    """Independent proof the text is about this company, or None."""
    host = website.lower().strip().strip("/").removeprefix("www.")
    if host and host in text.lower():
        return f"names its website {host}"
    for ln in legal_names:
        base = _base_legal(ln)
        if len(base) > 4 and base.lower() in text.lower():
            return f"names its legal entity {base}"
    for f in founders:
        if len(f.split()) >= 2 and f.lower() in text.lower():
            return f"names its founder {f}"
    return None


def lead(article: Article, name: str, max_chars: int = 1200) -> str:
    """The opening paragraphs, from the first one that names the company, up to max_chars."""
    start = next((i for i, p in enumerate(article.paragraphs[:8]) if names_company(p, name)), None)
    if start is None:
        return ""
    out = ""
    for p in article.paragraphs[start:start + 4]:
        if len(out) + len(p) > max_chars and out:
            break
        out += ("\n" if out else "") + p
    return out[:max_chars + 400]


def match(article: Article, name: str, website: str, legal_names: list[str], founders: list[str]) -> Match | None:
    """The article as a Match if it is about this company: named in the headline or
    the opening paragraphs, and, for an ambiguous name, with independent evidence."""
    first = lead(article, name)
    if not (names_company(article.title, name) or first):
        return None
    text = article.title + "\n" + "\n".join(article.paragraphs)
    ev = evidence(text, website, legal_names, founders)
    if ambiguous(name, text) and not ev:
        return None
    if not first:
        first = "\n".join(article.paragraphs[:2])[:1200]
    cat, amount = categorise(article.title)
    return Match(article, first, cat, amount, ev)


# ---------------------------------------------------------------- founders and founding year

_TOKEN = r"(?:[A-Z]\.|[A-Z][\w'-]+)"          # 'Harshil' or an initial 'K.', never 'Goyal.' ending a sentence
_PERSON = rf"{_TOKEN}(?: {_TOKEN}){{1,3}}"
_NAMES = rf"{_PERSON}(?:(?:,| and|, and) {_PERSON})*"
_VERB = r"(?:[Ff]ounded|[Ss]tarted|[Ee]stablished|[Ii]ncorporated)"


def founding_patterns(name: str) -> list[re.Pattern]:
    """Sentences whose subject is the company itself:
    'Founded in 2019 by A and B, Bengaluru-based Zepto ...' and
    'Zepto was founded in 2021 by A and B' / 'Zepto, founded by A in 2021, ...'."""
    n = re.escape(name)
    return [
        re.compile(rf"{_VERB} in (?P<year>(?:19|20)\d\d)(?: by (?P<names>{_NAMES}))?,\s+(?:[\w-]+\s+){{0,5}}?{n}(?![\w-])"),
        re.compile(rf"(?<![\w-]){n}(?:,| was| is| has been)?(?:(?!which|that|who|invest|back|acquir|partner|fund)[^.,]){{0,25}}?\b(?:was )?{_VERB}"
                   rf"(?: in (?P<year>(?:19|20)\d\d))?(?: by (?P<names>{_NAMES}))?(?: in (?P<year2>(?:19|20)\d\d))?"),
    ]


def sentence_with(text: str, start: int, end: int) -> str:
    dot, nl = text.rfind(". ", 0, start), text.rfind("\n", 0, start)
    a = max(dot + 2 if dot >= 0 else 0, nl + 1)
    b = text.find(". ", end)
    b = len(text) if b < 0 else b + 1
    return text[a:b].strip()


def founding_facts(lead_text: str, name: str) -> list[tuple[str, str, str]]:
    """(field, value, quote) from the first sentence in which the company itself
    was founded in a year (and by whom). The quote is the whole sentence."""
    for pat in founding_patterns(name):
        for m in pat.finditer(lead_text):
            year = m.group("year") or m.groupdict().get("year2")
            people = [p.strip().rstrip(".") for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", m.group("names") or "")
                      if len(p.split()) >= 2 and p.strip().rstrip(".") != name]
            if not year and not people:
                continue
            quote = sentence_with(lead_text, m.start(), m.end())
            out = [("news_founded", year, quote)] if year else []
            return out + [("news_founder", p, quote) for p in people]
    return []


def agreed_founding(per_article: list[list[tuple[str, str, str]]]) -> list[tuple[int, str, str, str]]:
    """Across articles, keep the founding year most of them give (ties: the
    earliest year), and founders from articles that agree with it or give no year.
    Returns (article index, field, value, quote)."""
    years: dict[str, int] = {}
    for facts in per_article:
        for f, v, _ in facts:
            if f == "news_founded":
                years[v] = years.get(v, 0) + 1
    best = sorted(years, key=lambda y: (-years[y], y))[0] if years else None
    out, seen = [], set()
    for i, facts in enumerate(per_article):
        y = next((v for f, v, _ in facts if f == "news_founded"), None)
        if y and y != best:
            continue
        for f, v, q in facts:
            if (f, v.lower()) not in seen:
                seen.add((f, v.lower()))
                out.append((i, f, v, q))
    return out
