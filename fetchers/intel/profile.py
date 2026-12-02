"""Turn a company's own web pages into checked claims about what it sells.

The model extracts; it is never the source. Each item must come with an
exact quote from one of the pages, and check_claim drops anything whose
numbers or names are not in that quote, or whose quote is not on the page.
"""

from __future__ import annotations

from .claims import Claim, ClaimRejected, check_claim

FIELDS = {
    "what_it_sells": "One or two plain sentences on what the company sells or offers.",
    "customers": "Who buys or uses it (for example: small businesses, consumers, banks).",
    "products": "Named products or services, one per item.",
    "named_customers": "Customer or partner organisations the company names on these pages.",
    "founders": "People these pages name as the company's founders or co-founders, one per item, by full name only.",
    "founded": "The year the company was founded, only if a page states it (value: just the year).",
    "team_size": "Team or employee size, only as a page states it (e.g. '500+ employees').",
    "investors": "Investors or backers these pages name, one organisation or person per item.",
    "offices": "Cities or countries where the pages say the company has offices.",
}

ITEM = {"type": "object", "properties": {
    "value": {"type": "string"},
    "quote": {"type": "string", "description": "Exact sentence copied from the page that supports the value."},
    "page": {"type": "integer", "description": "Number of the page the quote is from."},
}, "required": ["value", "quote", "page"]}

SCHEMA = {"type": "object", "properties": {f: {"type": "array", "items": ITEM} for f in FIELDS},
          "required": list(FIELDS)}


def build_prompt(company: str, pages: list[tuple[str, str]]) -> str:
    docs = "\n\n".join(f"=== PAGE {i} ({url}) ===\n{text}" for i, (url, text) in enumerate(pages))
    fields = "\n".join(f"- {k}: {v}" for k, v in FIELDS.items())
    return f"""You extract facts about {company} from its own web pages, below.

Rules:
- Use only these pages. Do not use outside knowledge.
- For every item, copy an exact supporting quote from the page, character for character.
- If the pages don't support a field, return an empty list for it. Never guess.
- Write values in plain, neutral language. No marketing adjectives.
- At most 6 items per field (10 for investors).

Fields:
{fields}

{docs}"""


def to_claims(company_slug: str, pages: list[tuple[str, str]], result: dict, model: str, company_name: str | None = None):
    """Yield (claim, rejection_reason or None) for each extracted item, plus
    an 'unavailable' claim for each field with nothing accepted."""
    for field in FIELDS:
        accepted = 0
        for item in result.get(field) or []:
            idx = item.get("page")
            if not isinstance(idx, int) or not 0 <= idx < len(pages):
                yield None, f"{field}: bad page number {idx!r}"
                continue
            url, text = pages[idx]
            claim = Claim(company=company_slug, field=field, value=(item.get("value") or "").strip(),
                          label="verified", extraction_method=f"llm:{model}", source_url=url,
                          source_name="Company website", quote=(item.get("quote") or "").strip())
            try:
                check_claim(claim, text, subject=company_name)
                accepted += 1
                yield claim, None
            except ClaimRejected as e:
                yield None, f"{field}: rejected {claim.value!r}: {e}"
        if not accepted:
            yield Claim(company=company_slug, field=field, value=None, label="unavailable",
                        extraction_method=f"llm:{model}"), None


def description_claim(company_slug: str, url: str, text: str, company_name: str | None = None) -> Claim:
    """The homepage's meta description as a Verified 'what it sells' claim: the
    company's own words, quoted in full, so the value is the quote."""
    return check_claim(Claim(company=company_slug, field="what_it_sells", value=text, label="verified",
                             extraction_method="meta-description", source_url=url, source_name="Company website",
                             quote=text), text, subject=company_name)
