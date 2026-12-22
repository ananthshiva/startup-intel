"""Store what each company states about itself on its own site, read by rules
with no model: its CIN and legal name, its schema.org facts and the profile
pages it links to (see intel/sitefacts.py).

Usage:
  SUPABASE_DB_URL=... python fetchers/fetch_sitefacts.py [slug ...]
  python fetchers/fetch_sitefacts.py --dry-run [N] [SHARD SHARDS]   # no database: print what it finds

A scheduled run (no slugs) visits companies never checked first, then the
least recently checked, each at most every 30 days, until BUDGET_MINUTES
(default 20) runs out. No AI, so every company is covered within days.
"""

from __future__ import annotations

import hashlib
import os
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from intel.refresh import Budget, read_companies  # noqa: E402
from intel.sitefacts import FIELDS, check_consistency, decode_cin, fetch_site, site_claims  # noqa: E402

TASK = "sitefacts"


def read(c: dict):
    pages = fetch_site(c["website"])
    claims, rejected, texts = site_claims(c["slug"], c["name"], pages)
    return pages, claims, rejected, texts


def summary(c: dict, pages, claims, rejected) -> str:
    got = Counter(cl.field for cl in claims)
    cin = next((cl.value for cl in claims if cl.field == "cin"), None)
    bits = [f"{len(pages)} pages"] + [f"{k}×{v}" if v > 1 else k for k, v in got.items()]
    bits += [f"{cl.field}={cl.value!r}" for cl in claims if cl.field in ("legal_name", "ld_legal_name", "ld_founded", "ld_employees")]
    if cin:
        bits.append(f"({decode_cin(cin).describe()})")
    bits += [f"warn: {w}" for w in check_consistency(claims)]
    if rejected:
        bits.append(f"{len(rejected)} rejected")
    return f"{c['name']}: " + ", ".join(bits)


def store(db, company_id: int, claims, texts: dict[str, str]) -> None:
    with db.transaction():
        new_ids = []
        for cl in claims:
            sid = db.execute(
                """insert into sources (url, source_name, retrieved_at, content_hash) values (%s, %s, now(), %s)
                   on conflict (url) do update set retrieved_at = now(), content_hash = excluded.content_hash
                   returning id""",
                (cl.source_url, cl.source_name, hashlib.sha256(texts[cl.source_url].encode()).hexdigest())).fetchone()[0]
            new_ids.append(db.execute(
                """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
                   values (%s, %s, %s, 'verified', %s, %s, %s, %s) returning id""",
                (company_id, cl.field, cl.value, sid, cl.quote, cl.extraction_method, cl.stale_after)).fetchone()[0])
        # Retire this task's earlier claims, including facts the site no longer states.
        db.execute(
            """update claims o set superseded_by = coalesce(
                 (select min(n.id) from claims n where n.id = any(%s) and n.field = o.field), o.id)
               where o.company_id = %s and o.field = any(%s) and o.superseded_by is null and not (o.id = any(%s))""",
            (new_ids, company_id, list(FIELDS), new_ids))
        cin = next((cl.value for cl in claims if cl.field == "cin"), None)
        if cin:   # companies.cin is unique: a CIN two brands share (one parent) stays on the first
            db.execute("""update companies set cin = %s where id = %s
                          and not exists (select 1 from companies where cin = %s and id <> %s)""",
                       (cin, company_id, cin, company_id))


def dry_run(args: list[str]) -> int:
    rows = read_companies()
    if len(args) >= 3:
        shard, shards = int(args[1]), int(args[2])
        rows = rows[shard::shards]
    rows = rows[: int(args[0])] if args else rows
    totals: Counter = Counter()
    for c in rows:
        pages, claims, rejected, _ = read(c)
        print(("ok   " if pages else "skip ") + summary(c, pages, claims, rejected), flush=True)
        for r in rejected[:3]:
            print(f"       - {r}")
        totals["companies"] += 1
        totals["reachable"] += bool(pages)
        for f in {cl.field for cl in claims}:
            totals[f] += 1
    print("\nTOTALS " + ", ".join(f"{k}: {v}" for k, v in totals.items()))
    return 0


def main(only: list[str]) -> int:
    import psycopg

    from intel.refresh import due, mark, upsert_companies

    rows = {c["slug"]: c for c in read_companies(only or None)}
    budget = Budget(0 if only else float(os.environ.get("BUDGET_MINUTES") or 20))
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        order = list(rows) if only else due(db, TASK, ids, timedelta(days=30))
        print(f"{len(order)} companies due for a site-facts check")
        for slug in order:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            c = rows[slug]
            try:
                pages, claims, rejected, texts = read(c)
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                mark(db, ids[slug], TASK, f"failed: {e}")
                continue
            if not pages:   # keep what we had; a site that's down today may be back tomorrow
                print(f"skip {c['name']}: homepage didn't load")
                mark(db, ids[slug], TASK, "homepage didn't load")
                continue
            store(db, ids[slug], claims, texts)
            line = summary(c, pages, claims, rejected)
            mark(db, ids[slug], TASK, line[len(c["name"]) + 2:])
            print("ok   " + line)
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(dry_run(a[1:]) if a[:1] == ["--dry-run"] else main(a))
