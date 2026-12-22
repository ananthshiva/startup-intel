"""Funding rounds from news headlines. The headline is the quote.

The model reads funding-related headlines and says which ones report a
raise, and what round, amount and investors the headline itself names.
We keep an item only if its amount and every investor name appear in the
headline, and its round word (Series B, Seed, ...) does too.
"""

from __future__ import annotations

import re

from .claims import _norm

ROUNDS = ["Pre-seed", "Seed", "Pre-Series A", "Series A", "Series B", "Series C", "Series D", "Series E",
          "Series F", "Series G", "Series H", "Debt", "Bridge", "Secondary", "Pre-IPO", "IPO", "Unspecified"]
STATUS = ["raised", "in_talks", "ipo", "not_a_raise"]

ITEM = {"type": "object", "properties": {
    "headline": {"type": "integer"},
    "status": {"type": "string", "enum": STATUS,
               "description": "raised = the company raised or announced a round; in_talks = reportedly in talks or planning; ipo = IPO filing, approval or listing; not_a_raise = anything else."},
    "round": {"type": "string", "enum": ROUNDS},
    "amount": {"type": "string", "description": "The amount exactly as written in the headline, or empty."},
    "investors": {"type": "array", "items": {"type": "string"}, "description": "Investor names exactly as written in the headline."},
}, "required": ["headline", "status", "round", "amount", "investors"]}
SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": ITEM}}, "required": ["items"]}


def item_text(headline: str, lead: str | None, lead_chars: int = 900) -> str:
    """What one item says: the headline, plus the article's opening when we have it."""
    return headline + (f"\n   Article opening: {lead[:lead_chars]}" if lead else "")


def build_prompt(company: str, headlines: list[str], leads: list[str | None] | None = None) -> str:
    leads = leads or [None] * len(headlines)
    lines = "\n".join(f"{i}. {item_text(h, l)}" for i, (h, l) in enumerate(zip(headlines, leads)))
    return f"""Below are news items about {company}: a headline, and for some the opening of the article.
For each item, classify it and extract only what that item's own text says. Do not use outside knowledge.

- round: the round named in the item; "Unspecified" if it doesn't name one.
- amount: copy the money amount exactly as written, or "" if none.
- investors: copy investor names exactly as written; [] if none. Do not include {company} itself.
- Only describe {company}'s own fundraising. An item about {company} investing in someone else is not_a_raise.
- The headline field is the item's number.

{lines}"""


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z₹$])|\n", text) if s.strip()]


def quote_for(clean: dict, headline: str, lead: str | None) -> str:
    """The shortest text that supports the round: the headline if it has every
    detail, else the headline plus the article sentences holding the rest."""
    def missing(text: str) -> list[str]:
        t = _norm(text)
        need = ([clean["amount"]] if clean["amount"] else []) + clean["investors"]
        if clean["round"] not in ("Unspecified", "Debt"):
            need.append(clean["round"])
        return [x for x in need if _norm(x).replace("-", " ") not in t.replace("-", " ")]
    if not lead or not missing(headline):
        return headline
    picked = []
    for s in _sentences(lead):
        if len(missing(headline + " " + " ".join(picked))) == 0:
            break
        if any(_norm(x).replace("-", " ") in _norm(s).replace("-", " ") for x in missing(headline + " " + " ".join(picked))):
            picked.append(s)
    return headline + " … " + " … ".join(picked)


def check_item(item: dict, headline: str) -> tuple[dict | None, str | None]:
    h = _norm(headline)
    if item.get("status") not in ("raised", "in_talks", "ipo"):
        return None, None
    rnd = item.get("round") if item.get("round") in ROUNDS else "Unspecified"
    if rnd not in ("Unspecified", "Debt") and _norm(rnd).replace("-", " ") not in h.replace("-", " "):
        rnd = "Unspecified"          # the headline doesn't actually name this round
    amount = (item.get("amount") or "").strip()
    if amount and _norm(amount) not in h:
        nums = re.findall(r"\d+(?:\.\d+)?", _norm(amount))
        if not nums or any(n not in h for n in nums):
            return None, f"amount {amount!r} not in headline"
    investors = []
    for inv in item.get("investors") or []:
        inv = inv.strip()
        if inv and _norm(inv) in h:
            investors.append(inv)
        elif inv:
            return None, f"investor {inv!r} not in headline"
    return {"status": item["status"], "round": rnd, "amount": amount, "investors": investors}, None


def round_text(r: dict) -> str:
    parts = []
    if r["status"] == "in_talks":
        parts.append("In talks:")
    if r["status"] == "ipo":
        parts.append("IPO:")
    if r["round"] != "Unspecified" and not (r["status"] == "ipo" and r["round"] == "IPO"):
        parts.append(r["round"])
    if r["amount"]:
        parts.append(r["amount"])
    if r["investors"]:
        parts.append("· " + ", ".join(r["investors"]))
    return " ".join(parts) or "Round (details not in headline)"
