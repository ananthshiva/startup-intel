"""Claims and the quote check.

The AI is never a source. It may only extract values from text we fetched.
Before a claim is stored, `check_claim` confirms that every number and name
in the value appears in the quoted source text, and that the quote itself
appears in the source document. Claims that fail are dropped, and the card
shows "Unavailable" instead of a guess.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

LABELS = ("verified", "reported", "estimate", "unavailable")

# Freshness limits from the plan. Fields not listed default to one year.
FRESHNESS = {
    "open_job": timedelta(days=7),
    "funding_round": timedelta(days=183),
    "headcount": timedelta(days=183),
    "li_team_size": timedelta(days=183),   # company size from a LinkedIn page
}
DEFAULT_FRESHNESS = timedelta(days=365)


@dataclass
class Claim:
    company: str
    field: str
    value: str | None
    label: str
    extraction_method: str
    source_url: str | None = None
    source_name: str | None = None
    quote: str | None = None
    published_at: str | None = None
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    method_note: str | None = None

    @property
    def stale_after(self) -> datetime:
        return self.retrieved_at + FRESHNESS.get(self.field, DEFAULT_FRESHNESS)


class ClaimRejected(ValueError):
    pass


def _norm(text: str) -> str:
    """Lower-case, unify unicode, collapse whitespace, drop thousands separators."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"(?<=\d)[,  ](?=\d{2,3}\b)", "", text)  # 1,20,000 / 120 000 -> 120000
    text = text.replace("’", "'")
    return re.sub(r"\s+", " ", text).strip()


_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_NAME = re.compile(r"\b[A-Z][\w&.'-]*(?:\s+[A-Z][\w&.'-]*)*")
# Capitalised words that are not names (sentence starts, units, currencies).
_NOT_NAMES = {"Rs", "INR", "USD", "Series", "Seed", "Pre", "The", "A", "An", "Crore", "Lakh", "Million", "Billion", "M", "Cr", "B", "K"}


def tokens_to_check(value: str) -> tuple[list[str], list[str]]:
    """Numbers and capitalised names in a value: the things a model could invent."""
    numbers = _NUMBER.findall(_norm(value))
    names = [n for n in _NAME.findall(value) if n not in _NOT_NAMES]
    return numbers, names


def _name_in(name: str, quote: str) -> bool:
    """A name counts as found if it, or its singular ('IPOs' -> 'IPO'), is in the quote."""
    n = _norm(name).rstrip(".,;:!?)")
    return n in quote or (len(n) > 2 and n.endswith("s") and n[:-1] in quote)


def check_claim(claim: Claim, source_text: str | None = None, subject: str | None = None) -> Claim:
    """Raise ClaimRejected unless the claim obeys the trust rules.

    `subject` is the company's own name. It may appear in a value without
    being in the quote ('Razorpay provides ...'), since the claim is about it.
    """
    if claim.label not in LABELS:
        raise ClaimRejected(f"unknown label {claim.label!r}")

    if claim.label == "unavailable":
        if claim.value is not None or claim.quote is not None:
            raise ClaimRejected("an unavailable claim has no value or quote")
        return claim

    if not claim.value:
        raise ClaimRejected("missing value")

    if claim.label == "estimate":
        if not claim.method_note:
            raise ClaimRejected("an estimate must say how it was made")
        return claim

    # verified / reported
    if not (claim.source_url and claim.source_name and claim.quote):
        raise ClaimRejected("verified and reported claims need a source URL, source name and quote")

    quote = _norm(claim.quote)
    if source_text is not None and quote not in _norm(source_text):
        raise ClaimRejected("the quote does not appear in the source document")

    numbers, names = tokens_to_check(claim.value)
    missing = [n for n in numbers if not re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", quote)]
    subj = _norm(subject) if subject else None
    missing += [n for n in names if not _name_in(n, quote) and _norm(n) != subj]
    if missing:
        raise ClaimRejected(f"not found in the quote: {', '.join(missing)}")
    return claim
