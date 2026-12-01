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


def build_prompt(company: str, headlines: list[str]) -> str:
    lines = "\n".join(f"{i}. {h}" for i, h in enumerate(headlines))
    return f"""Below are news headlines about {company}. For each headline, classify it and
extract only what the headline itself says. Do not use outside knowledge.

- round: the round named in the headline; "Unspecified" if the headline doesn't name one.
- amount: copy the money amount exactly as written, or "" if none.
- investors: copy investor names exactly as written; [] if none. Do not include {company} itself.
- Only describe {company}'s own fundraising. A headline about {company} investing in someone else is not_a_raise.

{lines}"""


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
