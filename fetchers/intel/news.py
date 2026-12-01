"""Company news from Google News RSS: headline, outlet, date and link only.

Categories and amounts come from simple rules on the headline, not from a
model, so every label can be traced to words in the headline itself.
"""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

UA = "startup-intel/0.1 (+https://github.com/ananthshiva/startup-intel)"

CATEGORIES = [   # first match wins
    ("layoffs", r"\blay ?offs?\b|\blays? off\b|\blaid off\b|\bjob cuts?\b|\bcuts? \d+ (?:jobs|employees|staff)|\bretrench"),
    ("acquisition", r"\bacquir(?:e|es|ed|ing)\b|\bacquisition\b|\bbuys?\b|\bmerg(?:er|es|ed)\b"),
    ("funding", r"\braises?\b|\braised\b|\bfunding\b|\bseries [a-h]\b|\bseed round\b|\bvaluation\b|\binvests?\b|\bunicorn\b|\bipo\b|\bdrhp\b"),
    ("leadership", r"\bceo\b|\bcto\b|\bcfo\b|\bcoo\b|\bco-?founder\b|\bappoint|\bsteps? down\b|\bresign|\bquits?\b|\bjoins as\b|\bexits?\b"),
    ("financials", r"\brevenue\b|\bprofit\b|\bloss(?:es)?\b|\bebitda\b|\bfy ?\d{2}\b|\bturnover\b"),
    ("legal", r"\brbi\b|\bsebi\b|\bpenalt|\bfined?\b|\blawsuit\b|\bcourt\b|\bprobe\b|\bed raid|\bnotice\b|\bban(?:s|ned)?\b"),
    ("partnership", r"\bpartners?\b|\bpartnership\b|\btie-?s? up\b|\bties up\b|\bcollaborat"),
]
AMOUNT = re.compile(r"(?:(?:\$|₹|rs\.?|inr|usd)\s?[\d,.]+\s?(?:mn|million|bn|billion|cr|crore|lakh|k)?\b"
                    r"|[\d,.]+\s?(?:crore|cr|million|mn|billion|bn)\b)", re.I)


@dataclass
class NewsItem:
    title: str
    url: str
    outlet: str | None
    published_at: object
    category: str
    amount: str | None


def feed_url(company: str, query: str | None = None) -> str:
    q = urllib.parse.quote(f'{query or chr(34) + company + chr(34)} when:180d')
    return f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"


def categorise(title: str) -> tuple[str, str | None]:
    t = title.lower()
    cat = next((name for name, pat in CATEGORIES if re.search(pat, t)), "other")
    m = AMOUNT.search(title) if cat in ("funding", "acquisition", "financials") else None
    return cat, (m.group(0).strip() if m else None)


def names_company(title: str, company: str) -> bool:
    """The headline must contain the company name exactly, with its capital
    letters, as a whole word: 'Glance' but not 'at a glance' or 'Zeta-Jones'."""
    forms = {company, company.capitalize()} if company.isupper() else {company}   # CRED / Cred
    return any(re.search(rf"(?<![\w-]){re.escape(f)}(?![\w-])", title) for f in forms)


def parse_feed(xml_text: str, company: str) -> list[NewsItem]:
    items = []
    root = ET.fromstring(xml_text)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        outlet = (it.findtext("source") or "").strip() or None
        if outlet and title.endswith(" - " + outlet):
            title = title[: -len(" - " + outlet)].strip()     # Google appends " - Outlet"
        # Keep only headlines that name the company, to avoid namesakes.
        if not names_company(title, company):
            continue
        try:
            published = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:  # noqa: BLE001
            published = None
        cat, amount = categorise(title)
        items.append(NewsItem(title, (it.findtext("link") or "").strip(), outlet, published, cat, amount))
    return items


def fetch_feed(company: str, query: str | None = None) -> str:
    req = urllib.request.Request(feed_url(company, query), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")
