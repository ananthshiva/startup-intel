"""Discovery source: small Indian startups that just raised money, from funding headlines.

Entrackr and Inc42 report seed, angel and Series A rounds as they happen. Their
headlines are read through Google News RSS (the feed the news fetcher already
uses), never by crawling the outlets' sites:

    "Gushwork raises $9 Mn in seed round led by Lightspeed"
    "Agritech Startup Agrizy Raises INR 10 Cr In Debt From SIDBI"

The headline gives a name, an amount and a stage, but no website, and the
articles don't link to the startups either. So the website is found by rules,
without AI: likely domains are tried from the name (agrizy.com, agrizy.in,
agrizy.ai...) and one is kept only when its homepage names the company and
shows it is Indian. A name with no such website is dropped. The probe then
checks the website again, like every other discovery source.

Pure functions are tested in tests/test_funding_news.py; fetch_text() and
fetch_page() are the only network calls.
"""

from __future__ import annotations

import html as htmllib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.requests import base_domain, norm_name, usable_website  # noqa: E402

UA = "startup-intel/0.1 (open-source research project)"
OUTLETS = {"entrackr.com": "Entrackr", "inc42.com": "Inc42"}
# Small rounds only: each query returns Google News' newest ~100 matching headlines.
TERMS = ["seed", "pre-seed", "angel", "pre-Series A", "Series A", "raises"]
WINDOW = "180d"

USD_PER_CRORE = 0.118          # ₹1 crore at about ₹85 to the dollar
MAX_USD_MN = 20.0              # bigger rounds are not small startups
SMALL_STAGES = {"pre-seed", "seed", "angel", "pre-series a", "series a", "bridge", "debt"}

VERB = re.compile(r"\s+(raises|raised|bags|secures|nets|gets|picks up|mops up|garners|receives|closes)\s+", re.I)
SKIP_TITLE = re.compile(r"funding galore|this week|weekly|roundup|round-up|startups raise|^\W*(how|why|what|when|exclusive interview)\b|"
                        r"\b(ipo|pre-ipo|acquires|acquisition|layoffs?)\b", re.I)
# Words that describe a company rather than name it ("Agritech Startup Agrizy").
DESCRIPTOR = re.compile(r"^(.*\b(start-?ups?|brand|platform|company|firm|maker|player|provider|marketplace|app|"
                        r"venture|unicorn|soonicorn|operator|manufacturer|developer|lender|nbfc|enabler)\s+)", re.I)
SECTOR_WORD = re.compile(r"^(\w*tech|saas|d2c|b2b|b2c|ai|ev|fintech|gaming|logistics|climate|healthcare|edtech|"
                         r"spacetech|deep-?tech|agritech|insurtech|proptech|web3|crypto|robotics|drone|beauty|fashion|"
                         r"food|wellness|biotech|medtech|ai-powered|ai-first|ai-native|indian|homegrown|"
                         r"[a-z]+-based|[a-z]+-headquartered|[a-z]+-backed|[a-z]+-led)$", re.I)
NAME_TOKEN = re.compile(r"^[A-Z0-9][\w.&'+!-]*$")
STAGE = re.compile(r"\b(pre-?seed|seed|angel|pre-?series\s+[a-z]|series\s+[a-z]|bridge|debt)\b", re.I)
AMOUNT = re.compile(r"(\$|usd\s*|rs\.?\s*|inr\s*|₹\s*)([\d.,]+)\s*(mn|million|m\b|cr|crore|k\b|lakh|bn|billion)?", re.I)

INDIA = re.compile(r"\bindia\b|₹|\+91[\s-]?\d|\bpvt\.?\s*ltd\b|private limited|\bllp\b|\bgstin\b|"
                   r"bengaluru|bangalore|mumbai|gurugram|gurgaon|noida|new delhi|pune|hyderabad|chennai|kolkata|"
                   r"ahmedabad|jaipur|kochi|indore|chandigarh|coimbatore|lucknow", re.I)
PARKED = re.compile(r"domain (?:name )?(?:is|may be) for sale|buy this domain|this domain is parked|"
                    r"parkingcrew|sedoparking|hugedomains|dan\.com/buy|afternic", re.I)
TLDS = ["com", "in", "ai", "io", "co", "co.in", "app", "tech", "so", "xyz", "club", "health", "money", "fi"]


def feed_url(outlet: str, term: str) -> str:
    q = urllib.parse.quote(f'site:{outlet} "{term}" when:{WINDOW}')
    return f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"


def parse_feed(xml_text: str) -> list[dict]:
    """Items of a Google News RSS feed: title (outlet suffix removed), link, date, outlet domain."""
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        src = item.find("source")
        outlet = base_domain(src.get("url", "")) if src is not None else ""
        if src is not None and src.text:
            title = re.sub(rf"\s+-\s+{re.escape(src.text.strip())}\s*$", "", title)
        date = ""
        try:
            date = parsedate_to_datetime(item.findtext("pubDate") or "").date().isoformat()
        except (TypeError, ValueError):
            pass
        out.append({"title": htmllib.unescape(title), "link": (item.findtext("link") or "").strip(),
                    "date": date, "outlet": outlet})
    return out


def usd_mn(amount: str) -> float | None:
    """'$9 Mn' -> 9.0, 'INR 10 Cr' -> 1.18, 'Rs 50 Lakh' -> 0.06; None when the headline gives no amount."""
    m = AMOUNT.search(amount or "")
    if not m:
        return None
    try:
        n = float(m.group(2).replace(",", ""))
    except ValueError:
        return None
    cur, unit = m.group(1).strip().lower(), (m.group(3) or "").lower()
    if cur.startswith("$") or cur.startswith("usd"):
        return n * {"bn": 1000, "billion": 1000, "k": 0.001}.get(unit, 1 if unit else 0.000001)
    crore = {"cr": 1, "crore": 1, "lakh": 0.01, "bn": 100, "billion": 100, "mn": 0.1, "million": 0.1}.get(unit)
    return n * crore * USD_PER_CRORE if crore else None


def company_name(subject: str) -> str:
    """The startup's name from the words before 'raises', or '' when they don't look like one.

    'Exclusive: Fintech startup Kivi' -> 'Kivi'; 'D2C brand The Whole Truth' -> 'The Whole Truth';
    'Bengaluru-based Agrizy' -> 'Agrizy'; 'Investors back new startups' -> ''."""
    s = re.sub(r"^\s*(\[[^\]]*\]|[\w ]{1,25}:)\s*", "", subject).strip(" '\"‘’“”")
    m = DESCRIPTOR.match(s)
    if m:
        s = s[m.end():]
    words = s.split()
    while len(words) > 1 and SECTOR_WORD.match(words[0].strip(",")):
        words.pop(0)
    words = [w.strip(",'’‘\"") for w in words]
    if not words or len(words) > 4 or not all(NAME_TOKEN.match(w) for w in words):
        return ""
    name = " ".join(words)
    return "" if norm_name(name) in {"", "startup", "startups", "indian", "india"} else name


def parse_headline(title: str) -> dict | None:
    """{'name', 'stage', 'usd_mn', 'round'} for a headline announcing one startup's small round, else None."""
    if SKIP_TITLE.search(title):
        return None
    m = VERB.search(title)
    if not m:
        return None
    name = company_name(title[:m.start()])
    if not name:
        return None
    rest = title[m.end():]
    st = STAGE.search(rest)
    stage = re.sub(r"\s+", " ", st.group(1).lower().replace("preseed", "pre-seed").replace("pre series", "pre-series")) if st else ""
    stage = re.sub(r"^pre(?=series|seed)", "pre-", stage)
    amt = usd_mn(rest)
    if stage and stage not in SMALL_STAGES:
        return None                    # Series B and later
    if amt is not None and amt > MAX_USD_MN:
        return None
    if not stage and amt is None:
        return None                    # neither a stage nor an amount: not clearly a funding round
    am = AMOUNT.search(rest)
    words = " ".join(x for x in ((am.group(0).strip() if am else ""), stage and f"{stage} round") if x)
    return {"name": name, "stage": stage, "usd_mn": amt, "round": words}


def headlines(feeds: list[str]) -> list[dict]:
    """One entry per startup: the newest small-round headline naming it."""
    seen: dict[str, dict] = {}
    for xml_text in feeds:
        for it in parse_feed(xml_text):
            h = parse_headline(it["title"])
            if not h or (it["outlet"] and it["outlet"] not in OUTLETS):
                continue
            key = norm_name(h["name"])
            if key and (key not in seen or it["date"] > seen[key]["date"]):
                seen[key] = {**it, **h}
    return sorted(seen.values(), key=lambda r: r["date"], reverse=True)


# ---- Finding the website ----------------------------------------------------

def domain_guesses(name: str) -> list[str]:
    """Likely domains for a startup name, most likely first."""
    base = re.sub(r"[^a-z0-9]", "", name.lower().replace("&", "and"))
    short = re.sub(r"[^a-z0-9]", "", re.sub(r"\b(ai|labs|technologies|tech|india|hq|app)\b", "", name.lower()))
    stems = list(dict.fromkeys(x for x in (base, short) if len(x) >= 3))
    out = [f"{s}.{t}" for s in stems for t in TLDS]
    for s in stems[:1]:
        out += [f"get{s}.com", f"try{s}.com", f"use{s}.com", f"{s}hq.com", f"{s}app.com", f"{s}india.com",
                f"{s}labs.com", f"{s}.co.in", f"go{s}.com"]
    if "-" not in name and " " in name:
        out.append("-".join(name.lower().split()) + ".com")
    return list(dict.fromkeys(out))


def _visible(html: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", t)).split())


def names_company(html: str, name: str) -> bool:
    """The homepage's title, og:site_name or first heading carries the company's name."""
    want = norm_name(name)
    if len(want) < 3:
        return False
    bits = re.findall(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)[:1]
    bits += re.findall(r'<meta[^>]+(?:property|name)=["\'](?:og:site_name|og:title|application-name)["\'][^>]+content=["\']([^"\']+)', html, re.I)
    bits += re.findall(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:site_name|og:title)', html, re.I)
    bits += re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.I | re.S)[:1]
    bits += re.findall(r'<img[^>]+alt=["\']([^"\']*logo[^"\']*)', html, re.I)[:2]
    return any(want in norm_name(_visible(b)) for b in bits)


def is_indian(html: str, site: str) -> bool:
    return site.endswith(".in") or bool(INDIA.search(_visible(html)[:400_000]))


def accept(site: str, code: int | None, final: str, html: str, name: str) -> str:
    """The website to record when this guess is the company's own site, else ''."""
    if code != 200 or not html or PARKED.search(html[:200_000]):
        return ""
    to = usable_website(final) or site
    if base_domain(to) != base_domain(site) and not norm_name(name) in norm_name(to.split(".")[0]):
        return ""                      # redirected to an unrelated domain (a marketplace, a parking page)
    if not names_company(html, name) or not is_indian(html, to):
        return ""
    return to


def fetch_page(url: str, timeout: int = 8) -> tuple[int | None, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read(1_500_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception:  # noqa: BLE001  (DNS failure, timeout, TLS error: the guess is wrong)
        return None, url, ""


def find_website(name: str, fetch=fetch_page) -> str:
    for site in domain_guesses(name):
        code, final, html = fetch("https://" + site)
        if code is None and not site.startswith("www."):
            code, final, html = fetch("https://www." + site)
        got = accept(site, code, final, html, name)
        if got:
            return got
    return ""


def fetch_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(10_000_000).decode("utf-8", "replace")


def collect(log=print, fetch=fetch_page, workers: int = 16) -> list[dict]:
    """Discovery rows for startups in recent small-round headlines whose website was found."""
    feeds = []
    for outlet in OUTLETS:
        for term in TERMS:
            try:
                feeds.append(fetch_text(feed_url(outlet, term)))
            except Exception as e:  # noqa: BLE001
                log(f"Funding news feed {outlet} '{term}' unavailable: {e}")
    found = headlines(feeds)
    log(f"Funding news: {len(found)} startups in small-round headlines")
    with ThreadPoolExecutor(workers) as ex:
        sites = list(ex.map(lambda h: find_website(h["name"], fetch), found))
    rows = []
    for h, site in zip(found, sites):
        if not site:
            continue
        outlet = OUTLETS.get(h["outlet"], h["outlet"] or "news")
        rows.append({"name": h["name"], "website": site, "city": "", "sector": "",
                     "source": f"Funding news ({outlet})", "source_url": h["link"],
                     "funding_news": f"{outlet} reported on {h['date']}: {h['title']}"})
    log(f"Funding news: website found for {len(rows)} of {len(found)}")
    return rows
