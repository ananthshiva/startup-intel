"""Build 'what it sells / who buys' claims from each company's own website.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/build_profiles.py [slug ...]
Old claims for a field are marked superseded, never deleted.
"""

from __future__ import annotations

import csv
import hashlib
import os
import sys
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel import gemini  # noqa: E402
from intel.pages import fetch_company_pages  # noqa: E402
from intel.profile import FIELDS, SCHEMA, build_prompt, to_claims  # noqa: E402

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


def main(only: list[str]) -> int:
    companies = list(csv.DictReader(open(ROOT / "data/companies.csv", encoding="utf-8")))
    if only:
        companies = [c for c in companies if c["slug"] in only]
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        for c in companies:
            row = db.execute("select id from companies where slug = %s", (c["slug"],)).fetchone()
            if not row:
                print(f"skip {c['name']}: not in database yet (run fetch_jobs first)")
                continue
            pages = fetch_company_pages(c["website"])
            if not pages:
                print(f"skip {c['name']}: no readable pages (site may need JavaScript)")
                continue
            try:
                result = gemini.generate_json(build_prompt(c["name"], pages), SCHEMA)
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                continue
            kept, rejected = [], []
            for claim, reason in to_claims(c["slug"], pages, result, gemini.MODEL, c["name"]):
                (kept.append(claim) if claim else rejected.append(reason))
            save(db, row[0], kept, dict(pages))
            facts = sum(1 for k in kept if k.label != "unavailable")
            print(f"ok   {c['name']}: {len(pages)} pages, {facts} facts kept, {len(rejected)} rejected")
            for r in rejected:
                print(f"       - {r}")
            time.sleep(6)   # stay well under free-tier rate limits
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
