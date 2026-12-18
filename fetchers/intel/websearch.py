"""Profile facts from Google search snippets of a company's LinkedIn and Crunchbase pages.

We never visit LinkedIn or Crunchbase. Gemini, with Google Search turned on,
reads the search results for the company and answers in a fixed line format.
Google returns, with the answer, which result each sentence drew on
(``groundingSupports`` -> ``groundingChunks``), and each result's site name.

A grounded answer is the model's summary of search results, not text we fetched,
so the usual quote check (value must be in a page we read) can't apply. Instead:

* a fact is kept only if its line of the answer is grounded in a result from
  linkedin.com or crunchbase.com, never in a result from any other site;
* its value must have the shape of the field (a year, a size band, an amount);
* the stored quote is the grounded sentence and the source is the result's
  page; the claim is labelled Reported with a method note saying all this.

The brief shows these after every other source, and they're cross-checked
against what other sources say (``agreement``).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import gemini

SITES = {"linkedin.com": "LinkedIn", "crunchbase.com": "Crunchbase"}
FIELDS = {
    "ws_team_size": "TEAM_SIZE",
    "ws_hq": "HEADQUARTERS",
    "ws_founded": "FOUNDED",
    "ws_total_funding": "TOTAL_FUNDING",
    "ws_last_round": "LAST_ROUND",
}
METHOD_NOTE = ("Gemini's summary of a Google search result from this site, matched to the result Google says it drew "
               "on. Not read from the page itself.")

SHAPES = {
    "ws_team_size": re.compile(r"^\d[\d,]*(?:\s*[-–]\s*\d[\d,]*|\+)?\s*(?:employees)?$", re.I),
    "ws_hq": re.compile(r"^[A-Z][\w .'-]{1,40}(?:,\s*[A-Z][\w .'-]{1,40}){0,2}$"),
    "ws_founded": re.compile(r"^(?:19[5-9]\d|20[0-2]\d)$"),
    "ws_total_funding": re.compile(r"^(?:US)?[$₹€£]\s?[\d.,]+\s?(?:[KMB]|Mn|Bn|million|billion|crore|Cr|lakh)?$", re.I),
    "ws_last_round": re.compile(r"^(?:Pre-seed|Seed|Angel|Pre-Series [A-Z]|Series [A-Z]\d?|Debt|Grant|Venture|Private Equity|"
                                r"Corporate|Convertible Note|IPO|Post-IPO|Secondary|Undisclosed)\b[\w ,.$₹()-]{0,60}$", re.I),
}


def build_prompt(name: str, website: str) -> str:
    return f"""Search Google for the company {name} ({website}), an Indian startup, on linkedin.com and crunchbase.com.
Using only what the LinkedIn and Crunchbase search results for this exact company say, answer in exactly these lines.
Write UNKNOWN when those results don't say it. No other text, no markdown.

TEAM_SIZE: <the company size or employee count as the result states it, e.g. 51-200 employees>
HEADQUARTERS: <city, as the result states it>
FOUNDED: <year>
TOTAL_FUNDING: <total funding amount as the result states it>
LAST_ROUND: <last funding round type, and its amount if stated>"""


@dataclass
class Grounded:
    text: str
    chunks: list[dict]       # [{"uri":..., "title":...}]
    supports: list[dict]     # [{"start":..., "end":..., "text":..., "chunks":[...]}]
    model: str


def parse_response(data: dict, model: str) -> Grounded:
    cand = data["candidates"][0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
    meta = cand.get("groundingMetadata") or {}
    chunks = [c.get("web", {}) for c in meta.get("groundingChunks", [])]
    supports = []
    for s in meta.get("groundingSupports", []):
        seg = s.get("segment", {})
        supports.append({"start": seg.get("startIndex", 0), "end": seg.get("endIndex", 0),
                         "text": seg.get("text", ""), "chunks": s.get("groundingChunkIndices", [])})
    return Grounded(text, chunks, supports, model)


def search(prompt: str, tries_per_model: int = 2) -> Grounded:
    """One grounded Gemini call. Raises on failure; see gemini.quota_exhausted."""
    if not gemini._CANDIDATES:
        gemini._CANDIDATES = gemini.pick_models()
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0}}).encode()
    errors = []
    for model in gemini._CANDIDATES:
        for i in range(tries_per_model):
            req = urllib.request.Request(gemini.URL.format(model=model), data=body, method="POST", headers={
                "Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
            t = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    return parse_response(json.loads(r.read()), model)
            except urllib.error.HTTPError as e:
                errors.append(f"{model}: HTTP {e.code}")
                print(f"  {model}: HTTP {e.code} after {time.monotonic() - t:.0f}s", flush=True)
                if e.code == 429 and b"exceeded your current quota" in (e.read() or b""):
                    # Search grounding's own quota (on a free-tier key it may be zero): no model will
                    # answer, so don't spend minutes retrying each one.
                    raise RuntimeError("Gemini call failed: " + "; ".join(errors)) from None
                if e.code not in (429, 500, 503):
                    break
            except Exception as e:  # noqa: BLE001
                errors.append(f"{model}: {e!r}"[:200])
                print(f"  {model}: {e!r} after {time.monotonic() - t:.0f}s"[:200], flush=True)
            time.sleep(15 * (i + 1))
    raise RuntimeError("Gemini call failed: " + "; ".join(errors))


def site_of(chunk: dict) -> str | None:
    """'linkedin.com' or 'crunchbase.com' when the result is from one of them."""
    title = (chunk.get("title") or "").lower().strip()
    for domain in SITES:
        if title == domain or title.endswith("." + domain) or f"//{domain}/" in (chunk.get("uri") or "") \
                or f".{domain}/" in (chunk.get("uri") or ""):
            return domain
    return None


def resolve(uri: str, timeout: int = 15) -> str:
    """The real page behind Google's grounding redirect link, without loading it."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    try:
        opener.open(urllib.request.Request(uri, method="HEAD"), timeout=timeout)
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location")
        if e.code in (301, 302, 303, 307, 308) and loc:
            return loc
    except Exception:  # noqa: BLE001
        pass
    return uri


@dataclass
class Fact:
    field: str
    value: str
    quote: str
    site: str          # 'linkedin.com' / 'crunchbase.com'
    uri: str


def facts(g: Grounded) -> tuple[list[Fact], list[str]]:
    """Facts whose answer line is grounded only in LinkedIn or Crunchbase results,
    and the reasons the others were dropped."""
    kept, dropped = [], []
    pos = 0      # Google's segment indices count UTF-8 bytes
    for line in g.text.splitlines(keepends=True):
        start, end = pos, pos + len(line.encode("utf-8"))
        pos = end
        m = re.match(r"\s*([A-Z_]+):\s*(.+?)\s*$", line)
        if not m:
            continue
        field = next((f for f, label in FIELDS.items() if label == m.group(1)), None)
        value = m.group(2).strip().strip("*").strip()
        if not field or value.upper().startswith("UNKNOWN"):
            continue
        if not SHAPES[field].match(value):
            dropped.append(f"{field} {value!r}: not the shape of a {m.group(1).lower()}")
            continue
        idx = set()
        for s in g.supports:   # supports overlapping this line, by position or by their text
            if (s["start"] < end and s["end"] > start) or (s["text"].strip() and s["text"].strip() in line):
                idx.update(s["chunks"])
        sites = {site_of(g.chunks[i]) for i in idx if 0 <= i < len(g.chunks)}
        if not idx:
            dropped.append(f"{field} {value!r}: not grounded in any search result")
            continue
        if None in sites or not sites:
            dropped.append(f"{field} {value!r}: grounded in a result from another site")
            continue
        site = "linkedin.com" if "linkedin.com" in sites else "crunchbase.com"
        uri = next(g.chunks[i].get("uri", "") for i in sorted(idx) if site_of(g.chunks[i]) == site)
        kept.append(Fact(field, value, line.strip(), site, uri))
    return kept, dropped


# ---------------------------------------------------------------- cross-checking

def _year(v: str) -> str | None:
    m = re.search(r"\b(?:19|20)\d\d\b", v or "")
    return m.group(0) if m else None


def agreement(fact: Fact, others: dict[str, list[str]]) -> str | None:
    """'agrees with ...' / 'differs from ...' against other sources' values for the
    same thing, or None when no other source has one. `others` maps a source
    description to its values."""
    if fact.field != "ws_founded":
        return None
    same, diff = [], []
    for src, values in others.items():
        ys = {y for v in values if (y := _year(v))}
        if not ys:
            continue
        (same if fact.value in ys else diff).append(src)
    if same:
        return "agrees with " + ", ".join(same)
    if diff:
        return "differs from " + ", ".join(diff)
    return None
