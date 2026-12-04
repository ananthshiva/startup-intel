"""Check AI results that a visitor's browser made with the visitor's own AI key
(Anthropic, OpenAI or Gemini).

The visitor controls everything their browser sends, so nothing in a
contribution is trusted: not the model's name, not the quotes, not the values.
What makes it safe to publish is the same rule as for our own runs, applied
more strictly:

* We fetch the source text ourselves (the company's own pages, or the job
  posting in our database). A contribution never supplies source text.
* Every quote must appear in that text (check_claim / check_analysis).
* Every meaningful word of a value must appear in its quote. Our own runs
  only require numbers and names to be quoted, because we trust our prompt;
  a visitor could otherwise attach a real quote to a value they wrote
  themselves ("a scam that ..."). With this rule a value can only restate
  the company's or the posting's own words.
"""

from __future__ import annotations

import re

from .claims import Claim, ClaimRejected, _norm
from .jobmatch import check_analysis
from .profile import FIELDS, to_claims

VISITOR = "visitor-key"            # appended to extraction_method / model for these results
MODEL_RE = re.compile(r"^(gemini|claude|gpt)-[a-z0-9.\-]{1,60}$")  # same as the ai_contributions check
MAX_ITEMS = {f: (10 if f == "investors" else 6) for f in FIELDS}
MAX_VALUE = 300

# Words a restatement may add without them being in the quote. Negations are
# deliberately not here: "does not sell X" must be quoted to be accepted.
FILLER = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "by", "at", "from", "as", "its",
          "it", "is", "are", "be", "that", "this", "which", "who", "their", "they", "them", "into", "via", "also",
          "such", "including", "e.g", "etc", "&", "-", "company", "companies"}


def _stem(w: str) -> str:
    for suf in ("ing", "ies", "es", "ed", "s", "ly"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def unquoted_words(value: str, quote: str, subject: str | None = None) -> list[str]:
    """Meaningful words of `value` that are not in `quote` (by word or stem)."""
    q = _norm(quote)
    q_words = set(re.findall(r"[\w+#.]+", q))
    q_stems = {_stem(w) for w in q_words}
    subj = set(re.findall(r"[\w+#.]+", _norm(subject))) if subject else set()
    out = []
    for w in re.findall(r"[\w+#.]+", _norm(value)):
        w = w.strip(".")
        if not w or w in FILLER or w in subj:
            continue
        if w in q_words or _stem(w) in q_stems or w in q:
            continue
        out.append(w)
    return out


def valid_model(model: object) -> str | None:
    return model if isinstance(model, str) and MODEL_RE.match(model) else None


def _items(raw: object) -> list[dict]:
    return [i for i in raw if isinstance(i, dict)] if isinstance(raw, list) else []


def profile_claims(slug: str, name: str, pages: list[tuple[str, str]], result: object, model: str):
    """(kept claims, rejection reasons) for a visitor's profile result, checked
    against pages we fetched ourselves."""
    if not isinstance(result, dict):
        return [], ["result is not an object"]
    clean, rejected = {}, []
    for f in FIELDS:
        items = _items(result.get(f))
        if len(items) > MAX_ITEMS[f]:
            rejected.append(f"{f}: {len(items) - MAX_ITEMS[f]} items over the limit")
        clean[f] = [{"value": str(i.get("value") or "")[:MAX_VALUE], "quote": str(i.get("quote") or "")[:1000],
                     "page": i.get("page")} for i in items[: MAX_ITEMS[f]]]
    kept = []
    for claim, reason in to_claims(slug, pages, clean, f"{model}:{VISITOR}", name):
        if claim is None:
            rejected.append(reason)
            continue
        if claim.label != "unavailable":
            extra = unquoted_words(claim.value or "", claim.quote or "", name)
            if extra:
                rejected.append(f"{claim.field}: rejected {claim.value!r}: words not in the quote: {', '.join(extra)}")
                continue
        kept.append(claim)
    # A field whose every item was dropped here still needs its 'unavailable' row.
    have = {c.field for c in kept if c.label != "unavailable"}
    kept = [c for c in kept if c.label != "unavailable" or c.field not in have]
    for f in FIELDS:
        if not any(c.field == f for c in kept):
            kept.append(Claim(company=slug, field=f, value=None, label="unavailable",
                              extraction_method=f"llm:{model}:{VISITOR}"))
    return kept, rejected


def job_analysis(result: object, description: str) -> tuple[dict, int]:
    """check_analysis, plus: responsibility and experience text may only use the posting's words."""
    if not isinstance(result, dict):
        raise ClaimRejected("result is not an object")
    raw = {"skills": _items(result.get("skills"))[:15],
           "experience": _items(result.get("experience"))[:1],
           "responsibilities": _items(result.get("responsibilities"))[:6]}
    clean, rejected = check_analysis(raw, description)
    resp = [r for r in clean["responsibilities"] if not unquoted_words(r["text"], r["quote"])]
    rejected += len(clean["responsibilities"]) - len(resp)
    clean["responsibilities"] = resp
    if clean["experience"] and unquoted_words(clean["experience"]["text"], clean["experience"]["quote"]):
        clean["experience"] = None
        rejected += 1
    return clean, rejected


# A headline the visitor's model calls a raise must at least read like one.
FUNDING_WORDS = re.compile(r"\b(rais\w*|fund\w*|round|series|seed|invest\w*|backed|secur\w*|bags?|nets?|closes?|"
                           r"ipo|listing|valuation|in talks|capital|debt|crore|million|billion|\$|₹|rs\.?|inr|usd)",
                           re.IGNORECASE)


def funding_rows(result: object, news: list[tuple]) -> tuple[dict, list[tuple | None]]:
    """Line up a visitor's funding result with our own headlines.

    The browser numbered headlines from the list it was shown and sends their
    URLs; each number is mapped back to the headline we hold for that URL (the
    headline text, outlet and date always come from our database). Unknown
    URLs map to nothing, so their items are dropped."""
    if not isinstance(result, dict):
        raise ClaimRejected("result is not an object")
    by_url = {row[1]: row for row in news}
    urls = result.get("urls") if isinstance(result.get("urls"), list) else []
    rows = [by_url.get(u) if isinstance(u, str) else None for u in urls[:60]]
    items = [i for i in _items(result.get("items"))[:60]
             if isinstance(i.get("headline"), int) and 0 <= i["headline"] < len(rows)
             and rows[i["headline"]] is not None and FUNDING_WORDS.search(rows[i["headline"]][0])]
    return {"items": items}, rows
