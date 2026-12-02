"""Build 'what it sells / who buys' claims from each company's own website.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/build_profiles.py [slug ...]
Old claims for a field are marked superseded, never deleted. See main() for
how a scheduled run (no slugs) spreads ~1,000 companies over the free tiers.
"""

from __future__ import annotations

import hashlib
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel import gemini  # noqa: E402
from intel.claims import ClaimRejected  # noqa: E402
from intel.pages import fetch_company_pages, homepage_description  # noqa: E402
from intel.profile import FIELDS, SCHEMA, build_prompt, description_claim, to_claims  # noqa: E402
from intel.refresh import Budget, due, mark, read_companies, upsert_companies  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def save(db, company_id: int, claims, pages_by_url: dict[str, str]) -> None:
    with db.transaction():
        new_ids = []
        for c in claims:
            source_id = None
            if c.source_url:
                source_id = db.execute(
                    """insert into sources (url, source_name, retrieved_at, content_hash) values (%s, %s, now(), %s)
                       on conflict (url) do update set retrieved_at = now(), content_hash = excluded.content_hash
                       returning id""",
                    (c.source_url, c.source_name,
                     hashlib.sha256(pages_by_url[c.source_url].encode()).hexdigest())).fetchone()[0]
            new_ids.append(db.execute(
                """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
                   values (%s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                (company_id, c.field, c.value, c.label, source_id, c.quote, c.extraction_method,
                 c.stale_after)).fetchone()[0])
        # Supersede this company's previous claims for these fields.
        db.execute(
            """update claims o set superseded_by = (
                   select min(n.id) from claims n where n.id = any(%s) and n.field = o.field)
               where o.company_id = %s and o.field = any(%s) and o.superseded_by is null and not (o.id = any(%s))""",
            (new_ids, company_id, list(FIELDS), new_ids))


def store_profile(db, company_id: int, kept, pages: list[tuple[str, str]]) -> int:
    """Save checked profile claims and note the run. Returns the number of facts kept."""
    # Keep the homepage's own description rather than replace it with "unavailable".
    if db.execute("""select 1 from claims where company_id = %s and field = 'what_it_sells' and superseded_by is null
                     and extraction_method = 'meta-description'""", (company_id,)).fetchone():
        kept = [k for k in kept if not (k.field == "what_it_sells" and k.label == "unavailable")]
    save(db, company_id, kept, dict(pages))
    mark(db, company_id, "profile", "ok")
    return sum(1 for k in kept if k.label != "unavailable")


def ai_profile(db, c: dict, company_id: int) -> str:
    """Full profile from the company's pages via Gemini. Returns 'quota' when the free tier is used up."""
    try:
        pages = fetch_company_pages(c["website"])
    except Exception as e:  # noqa: BLE001
        print(f"FAIL {c['name']}: {e}")
        mark(db, company_id, "profile", f"failed: {e}")
        return "failed"
    if not pages:
        print(f"skip {c['name']}: no readable pages (site may need JavaScript)")
        mark(db, company_id, "profile", "no readable pages")
        return "no pages"
    try:
        result = gemini.generate_json(build_prompt(c["name"], pages), SCHEMA)
    except Exception as e:  # noqa: BLE001
        print(f"FAIL {c['name']}: {e}")
        if gemini.quota_exhausted(e):
            return "quota"                  # not marked, so it is first in line next time
        mark(db, company_id, "profile", f"failed: {e}")
        return "failed"
    kept, rejected = [], []
    for claim, reason in to_claims(c["slug"], pages, result, gemini.MODEL, c["name"]):
        (kept.append(claim) if claim else rejected.append(reason))
    facts = store_profile(db, company_id, kept, pages)
    print(f"ok   {c['name']}: {len(pages)} pages, {facts} facts kept, {len(rejected)} rejected")
    for r in rejected:
        print(f"       - {r}")
    time.sleep(6)   # stay well under free-tier rate limits
    return "ok"


def basic_profile(db, c: dict, company_id: int) -> None:
    """No model: the homepage's own description as 'what it sells'. Never
    replaces a line an AI profile already found."""
    has = db.execute("""select 1 from claims where company_id = %s and field = 'what_it_sells'
                        and superseded_by is null and label <> 'unavailable'""", (company_id,)).fetchone()
    if has:
        mark(db, company_id, "profile_basic", "already has a profile")
        return
    try:
        found = homepage_description(c["website"])
    except Exception as e:  # noqa: BLE001
        print(f"FAIL {c['name']}: {e}")
        mark(db, company_id, "profile_basic", f"failed: {e}")
        return
    if not found:
        print(f"skip {c['name']}: no usable description on its homepage")
        mark(db, company_id, "profile_basic", "no description")
        return
    url, text = found
    try:
        claim = description_claim(c["slug"], url, text, c["name"])
    except ClaimRejected as e:
        mark(db, company_id, "profile_basic", f"rejected: {e}")
        return
    with db.transaction():
        sid = db.execute(
            """insert into sources (url, source_name, retrieved_at, content_hash) values (%s, %s, now(), %s)
               on conflict (url) do update set retrieved_at = now() returning id""",
            (url, claim.source_name, hashlib.sha256(text.encode()).hexdigest())).fetchone()[0]
        new = db.execute(
            """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
               values (%s, 'what_it_sells', %s, 'verified', %s, %s, %s, %s) returning id""",
            (company_id, claim.value, sid, claim.quote, claim.extraction_method, claim.stale_after)).fetchone()[0]
        db.execute("""update claims set superseded_by = %s where company_id = %s and field = 'what_it_sells'
                      and superseded_by is null and id <> %s""", (new, company_id, new))
    mark(db, company_id, "profile_basic", "ok")
    print(f"ok   {c['name']}: homepage description")


def main(only: list[str], ai: bool = True) -> int:
    """Named companies get a full AI profile (or, with ai=False, the homepage's
    description, leaving the AI profile to the visitor's own Gemini key).
    With none named, two passes:
    1. AI profiles for up to MAX_COMPANIES (default 15) companies that are due:
       never profiled first, then the oldest, each at most weekly. The Gemini
       free tier allows only a few dozen requests a day across all workflows.
    2. For the rest, until BUDGET_MINUTES (default 8) runs out: the homepage's
       own description as a sourced 'what it sells' line, with no model, so
       every company gets one within days instead of months."""
    rows = {c["slug"]: c for c in read_companies(only or None)}
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        if only:
            for slug in rows:
                (ai_profile if ai else basic_profile)(db, rows[slug], ids[slug])
            return 0
        budget = Budget(float(os.environ.get("BUDGET_MINUTES") or 8))
        cap = int(os.environ.get("MAX_COMPANIES") or 15)
        order = due(db, "profile", ids, timedelta(days=7))
        print(f"AI profiles: {len(order)} companies due; doing up to {cap}")
        for slug in order[:cap] if os.environ.get("GEMINI_API_KEY") else []:
            if not budget.left() or ai_profile(db, rows[slug], ids[slug]) == "quota":
                print("stopping AI profiles for today (time or Gemini quota used up)")
                break
        order = due(db, "profile_basic", ids, timedelta(days=30))
        print(f"Homepage descriptions: {len(order)} companies due")
        for slug in order:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            basic_profile(db, rows[slug], ids[slug])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
