"""Check company details saved from LinkedIn company pages and store the ones that pass.

The browser extension files them in page_facts when a reader presses Save on a
company's LinkedIn page. For each pending row, `intel.linkedin.check_page`
confirms the page is about that company and each value has LinkedIn's shape
and sits in its quote. What passes becomes Reported claims (li_founded,
li_team_size, li_headquarters, li_industry, li_specialties, li_website) citing
the page; a later save of the same company replaces them, and an unchanged
value only has its date refreshed. It never fetches LinkedIn.

Usage: SUPABASE_DB_URL=... python fetchers/process_page_facts.py [max_rows]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel.claims import ClaimRejected  # noqa: E402
from intel.linkedin import CLAIM_FIELDS, SOURCE_NAME, check_page  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
KEEP_DAYS = 30   # processed rows are deleted after this; what passed lives on as claims


def tracked() -> dict[str, dict]:
    """Every startup with a brief page, by slug (web/lib/directory.json), for companies not in the database yet."""
    items = json.loads((ROOT / "web/lib/directory.json").read_text(encoding="utf-8"))
    return {d["l"]: {"slug": d["l"], "name": d["n"], "website": d.get("w") or ""} for d in items}


def company_row(db, slug: str, directory: dict[str, dict]) -> tuple[int, dict] | None:
    row = db.execute("select id, slug, name, website from companies where slug = %s", (slug,)).fetchone()
    if row:
        return row[0], {"slug": row[1], "name": row[2], "website": row[3] or ""}
    d = directory.get(slug)
    if not d:
        return None
    # Tracked, but the fetchers haven't added it yet: add it as they would.
    cid = db.execute("""insert into companies (slug, name, website) values (%s, %s, %s)
                        on conflict (slug) do update set slug = excluded.slug returning id""",
                     (d["slug"], d["name"], d["website"] or None)).fetchone()[0]
    return cid, d


def store(db, company_id: int, claims) -> int:
    """Write the claims, superseding this company's earlier LinkedIn claims for those fields. Returns how many changed."""
    url = claims[0].source_url
    source_id = db.execute(
        """insert into sources (url, source_name, retrieved_at) values (%s, %s, now())
           on conflict (url) do update set retrieved_at = now() returning id""", (url, SOURCE_NAME)).fetchone()[0]
    current = {f: (cid, v, src) for cid, f, v, src in db.execute(
        """select id, field, value, source_id from claims
           where company_id = %s and field = any(%s) and superseded_by is null""",
        (company_id, CLAIM_FIELDS)).fetchall()}
    changed = 0
    for c in claims:
        old = current.get(c.field)
        if old and old[1] == c.value and old[2] == source_id:
            db.execute("update claims set stale_after = %s where id = %s", (c.stale_after, old[0]))
            continue
        new = db.execute(
            """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
               values (%s, %s, %s, %s, %s, %s, %s, %s) returning id""",
            (company_id, c.field, c.value, c.label, source_id, c.quote, c.extraction_method, c.stale_after)).fetchone()[0]
        db.execute("""update claims set superseded_by = %s where company_id = %s and field = %s
                      and superseded_by is null and id <> %s""", (new, company_id, c.field, new))
        changed += 1
    return changed


def finish(db, rid, status, kept=None, note=None):
    db.execute("update page_facts set status = %s, kept = %s, note = %s, processed_at = now() where id = %s",
               (status, kept, note, rid))
    db.commit()
    print(f"{status:9} {kept if kept is not None else '-'} {note or ''}")


def main(limit: int = 50) -> int:
    directory = tracked()
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        pending = db.execute("""select id, company_slug, source_url, page_name, facts from page_facts
                                where status = 'pending' order by created_at limit %s""", (limit,)).fetchall()
        print(f"{len(pending)} saved LinkedIn pages to check")
        for rid, slug, url, name, facts in pending:
            try:
                found = company_row(db, slug, directory)
                if not found:
                    finish(db, rid, "rejected", note=f"no company {slug!r}")
                    continue
                company_id, company = found
                claims = check_page(company, url, name, facts)
                changed = store(db, company_id, claims)
                db.commit()
                finish(db, rid, "accepted", len(claims), f"{company['slug']}: {changed} new or changed")
            except ClaimRejected as e:
                db.rollback()
                finish(db, rid, "rejected", note=f"{slug}: {e}"[:300])
            except Exception as e:  # noqa: BLE001  one bad row shouldn't stop the rest
                db.rollback()
                finish(db, rid, "rejected", note=f"{slug}: processing failed: {str(e)[:200]}")
        db.execute("delete from page_facts where status <> 'pending' and processed_at < now() - make_interval(days => %s)",
                   (KEEP_DAYS,))
        db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 50))
