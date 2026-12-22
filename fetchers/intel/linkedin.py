"""Checks for company details read from a company's LinkedIn page.

The browser extension reads a company page's About details (founded, company
size, headquarters, industry, specialties, website) and, when the reader
presses Save, files them in page_facts with the page's link. We never fetch
LinkedIn, so we can't compare them with the page ourselves. Instead:

1. the page must be about the company it was saved to: its website must be on
   the company's own domain; if the page lists no website, its name must match
   the company's;
2. each value must have the shape LinkedIn gives it (a year, "11-50 employees")
   and sit inside its quote, the page's own "Label: value" text, which then
   passes the usual quote check;
3. the claims are Reported, cite the LinkedIn page, and are marked
   `extension:linkedin`, so a reader can open the page and compare.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from .claims import Claim, ClaimRejected, check_claim
from .requests import base_domain, norm_name

SOURCE_NAME = "LinkedIn company page"
METHOD = "extension:linkedin"
LINKEDIN_URL = re.compile(r"^https://www\.linkedin\.com/company/[a-z0-9][a-z0-9_.-]{0,99}/$")

# Extension field -> claim field. "li_" keeps them apart from other sources'
# claims for the same thing (wd_founded, wp_employees ...).
FIELDS = {
    "founded": "li_founded",
    "team_size": "li_team_size",
    "headquarters": "li_headquarters",
    "industry": "li_industry",
    "specialties": "li_specialties",
    "website": "li_website",
}
CLAIM_FIELDS = list(FIELDS.values())

_SHAPES = {
    "founded": re.compile(r"(1[89]\d\d|20\d\d)"),
    "team_size": re.compile(r"(\d{1,3}(,\d{3})*|\d+)(\s*-\s*(\d{1,3}(,\d{3})*|\d+))?\+?\s+employees?", re.I),
    "website": re.compile(r"(https?://)?[\w.-]+\.[a-z]{2,}(/\S*)?", re.I),
}
_MAX = {"founded": 4, "team_size": 60, "headquarters": 120, "industry": 120, "specialties": 500, "website": 200}


def _clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def check_page(company: dict, source_url: str, page_name: str | None, facts: dict, now: datetime | None = None) -> list[Claim]:
    """The claims to store for one saved page, or ClaimRejected saying why none can be.

    `company` has the slug, name and website we hold for it."""
    if not LINKEDIN_URL.match(source_url or ""):
        raise ClaimRejected("not a LinkedIn company page link")
    if not isinstance(facts, dict):
        raise ClaimRejected("no details")

    ours = base_domain(company.get("website") or "")
    site = facts.get("website") if isinstance(facts.get("website"), dict) else None
    theirs = base_domain(_clean(site.get("value"))) if site else ""
    if ours and theirs:
        if ours != theirs:
            raise ClaimRejected(f"the LinkedIn page's website is {theirs}, not {company['name']}'s {ours}")
    elif not page_name or norm_name(page_name) != norm_name(company["name"]):
        raise ClaimRejected(f"the LinkedIn page ({page_name or 'no name'}) doesn't name {company['name']}"
                            + ("" if theirs or not ours else " and lists no website to match"))

    now = now or datetime.now(timezone.utc)
    claims, year = [], now.year
    for field, cfield in FIELDS.items():
        f = facts.get(field)
        if not isinstance(f, dict):
            continue
        value, quote = _clean(f.get("value")), _clean(f.get("quote"))
        if not value or len(value) > _MAX[field] or value not in quote or len(quote) > _MAX[field] + 40:
            continue
        shape = _SHAPES.get(field)
        if shape and not shape.fullmatch(value):
            continue
        if field == "founded" and int(value) > year:
            continue
        claim = Claim(company=company["slug"], field=cfield, value=value, label="reported", extraction_method=METHOD,
                      source_url=source_url, source_name=SOURCE_NAME, quote=quote, retrieved_at=now)
        try:
            claims.append(check_claim(claim, subject=company["name"]))
        except ClaimRejected:
            continue
    if not claims:
        raise ClaimRejected("none of the details passed the checks")
    return claims
