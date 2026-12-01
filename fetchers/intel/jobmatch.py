"""Extract what a job posting asks for, with quotes, and check every item.

The model only extracts. A skill is kept only if its quote appears in the
posting and the skill's name appears in its quote, so the model cannot add
skills the company never asked for. Advice shown to users is built from
fixed templates in the web app, not written by the model.
"""

from __future__ import annotations

import hashlib
import re

from .claims import _norm

CATEGORIES = ["technical", "tool", "domain", "analytical", "communication", "leadership", "other"]

SKILL = {"type": "object", "properties": {
    "name": {"type": "string", "description": "Short skill name, using the posting's own words (e.g. 'SQL', 'Stakeholder management')."},
    "importance": {"type": "string", "enum": ["required", "preferred"]},
    "category": {"type": "string", "enum": CATEGORIES},
    "quote": {"type": "string", "description": "Exact text copied from the posting that names this skill."},
}, "required": ["name", "importance", "category", "quote"]}

QUOTED = {"type": "object", "properties": {
    "text": {"type": "string"}, "quote": {"type": "string"}}, "required": ["text", "quote"]}

ANALYSIS = {"type": "object", "properties": {
    "job": {"type": "integer"},
    "skills": {"type": "array", "items": SKILL},
    "experience": {"type": "array", "items": QUOTED, "description": "At most one item: years or level of experience asked for."},
    "responsibilities": {"type": "array", "items": QUOTED},
}, "required": ["job", "skills", "experience", "responsibilities"]}

SCHEMA = {"type": "object", "properties": {"analyses": {"type": "array", "items": ANALYSIS}}, "required": ["analyses"]}


def description_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode()).hexdigest()


def build_prompt(jobs: list[tuple[int, str, str]]) -> str:
    """jobs: [(number, title, description)]"""
    posts = "\n\n".join(f"=== JOB {n}: {title} ===\n{desc[:12000]}" for n, title, desc in jobs)
    return f"""For each job posting below, extract what the employer asks for.

Rules:
- Use only the posting text. No outside knowledge, no assumptions about the role.
- skills: each distinct skill, tool, language or ability the posting asks for (at most 15).
  Name it in the posting's own words. Mark "preferred" only if the posting says nice-to-have,
  preferred, bonus, plus or similar; otherwise "required".
- experience: the years or level of experience asked for, if stated. Otherwise an empty list.
- responsibilities: up to 6 main things the person will do, in plain short phrases.
- Every item needs a quote copied exactly, character for character, from that posting.
- Return one analysis per job, with "job" set to the job number.

{posts}"""


def _in(needle: str, hay: str) -> bool:
    return bool(needle) and _norm(needle) in hay


def _name_supported(name: str, quote_n: str) -> bool:
    """Every meaningful word of the skill name must appear in the quote."""
    words = [w for w in re.findall(r"[a-z0-9+#.]+", _norm(name)) if len(w) > 1 or w in {"c", "r"}]
    words = [w.strip(".") for w in words if w not in {"and", "or", "of", "the", "in", "to", "with", "for"}]
    return bool(words) and all(w in quote_n or (w.endswith("s") and w[:-1] in quote_n) for w in words)


def check_analysis(raw: dict, description: str) -> tuple[dict, int]:
    """Return (clean analysis, number of rejected items)."""
    desc_n = _norm(description)
    rejected = 0
    skills, seen = [], set()
    for s in raw.get("skills") or []:
        name, quote = (s.get("name") or "").strip(), (s.get("quote") or "").strip()
        if not (_in(quote, desc_n) and _name_supported(name, _norm(quote))):
            rejected += 1
            continue
        key = _norm(name)
        if key in seen:
            continue
        seen.add(key)
        skills.append({"name": name, "importance": s.get("importance") if s.get("importance") in ("required", "preferred") else "required",
                       "category": s.get("category") if s.get("category") in CATEGORIES else "other", "quote": quote})

    def quoted(items, limit):
        nonlocal rejected
        out = []
        for it in items or []:
            if _in((it.get("quote") or "").strip(), desc_n) and (it.get("text") or "").strip():
                out.append({"text": it["text"].strip(), "quote": it["quote"].strip()})
            else:
                rejected += 1
        return out[:limit]

    exp = quoted(raw.get("experience"), 1)
    # Numbers in the experience text must be in its quote ("3+ years").
    if exp and any(n not in _norm(exp[0]["quote"]) for n in re.findall(r"\d+", exp[0]["text"])):
        rejected += 1
        exp = []
    return {"skills": skills, "experience": exp[0] if exp else None,
            "responsibilities": quoted(raw.get("responsibilities"), 6)}, rejected
