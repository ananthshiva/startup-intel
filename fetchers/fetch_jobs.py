"""Load companies from data/companies.csv and sync their open jobs.

Usage: SUPABASE_DB_URL=... python fetchers/fetch_jobs.py [slug ...]
Jobs that disappear from a board are marked closed, not deleted. Their posting
text is cleared 30 days after they close, to keep the database small.
Every company in the file gets a companies row (and so a brief page); only
those with a public board we can read (ats set) have jobs synced.
"""

from __future__ import annotations

import csv
import hashlib
import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel.ats import board_api_url, fetch, parse  # noqa: E402
from intel.refresh import read_companies, upsert_companies  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
KEEP_CLOSED_DAYS = 30  # days a closed job keeps its posting text
SOURCE_NAMES = {"greenhouse": "Greenhouse job board", "lever": "Lever job board", "ashby": "Ashby job board"}


def main(only: list[str] | None = None) -> int:
    companies = [c for c in csv.DictReader(open(ROOT / "data/companies.csv", encoding="utf-8"))
                 if c.get("ats") in SOURCE_NAMES and (not only or c["slug"] in only)]
    failures = 0
    with psycopg.connect(os.environ["SUPABASE_DB_URL"], autocommit=False) as db:
        tracked = upsert_companies(db, read_companies(only or None))
        db.commit()
        print(f"{len(tracked)} companies tracked; {len(companies)} with a job board to sync")
        for c in companies:
            try:
                url = board_api_url(c["ats"], c["board"])
                body = fetch(url)
                jobs = parse(c["ats"], c["board"], body)
            except Exception as e:  # noqa: BLE001
                failures += 1
                print(f"FAIL {c['name']}: {e}")
                continue
            with db.transaction():
                company_id = db.execute(
                    """insert into companies (slug, name, website) values (%s, %s, %s)
                       on conflict (slug) do update set name = excluded.name, website = excluded.website
                       returning id""", (c["slug"], c["name"], c["website"])).fetchone()[0]
                board_id = db.execute(
                    """insert into job_boards (company_id, ats, board) values (%s, %s, %s)
                       on conflict (ats, board) do update set company_id = excluded.company_id
                       returning id""", (company_id, c["ats"], c["board"])).fetchone()[0]
                source_id = db.execute(
                    """insert into sources (url, source_name, retrieved_at, content_hash)
                       values (%s, %s, now(), %s)
                       on conflict (url) do update set retrieved_at = now(), content_hash = excluded.content_hash
                       returning id""",
                    (url, SOURCE_NAMES[c["ats"]], hashlib.sha256(body.encode()).hexdigest())).fetchone()[0]
                for j in jobs:
                    db.execute(
                        """insert into jobs (company_id, board_id, external_id, title, location, department,
                               employment_type, description_text, compensation, posting_url, apply_url, source_id)
                           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           on conflict (board_id, external_id) do update set
                               title = excluded.title, location = excluded.location,
                               department = excluded.department, employment_type = excluded.employment_type,
                               description_text = excluded.description_text, compensation = excluded.compensation,
                               posting_url = excluded.posting_url, apply_url = excluded.apply_url,
                               source_id = excluded.source_id, last_seen_at = now(), closed_at = null""",
                        (company_id, board_id, j.external_id, j.title, j.location, j.department,
                         j.employment_type, j.description_text, j.compensation, j.posting_url, j.apply_url, source_id))
                closed = db.execute(
                    """update jobs set closed_at = now()
                       where board_id = %s and closed_at is null and not (external_id = any(%s))""",
                    (board_id, [j.external_id for j in jobs])).rowcount
            print(f"ok   {c['name']}: {len(jobs)} open, {closed} closed since last run")
        try:
            cleared, deleted, contribs = db.execute(
                "select * from prune_closed_jobs(%s)", (KEEP_CLOSED_DAYS,)).fetchone()
            db.commit()
            print(f"cleanup: cleared the posting text of {cleared} jobs closed over {KEEP_CLOSED_DAYS} days ago; "
                  f"deleted {deleted} old company requests and {contribs} processed AI results")
        except psycopg.Error as e:  # e.g. migration 0013 not applied yet; the job sync above still counts
            db.rollback()
            print(f"cleanup skipped: {e}")
    return 1 if companies and failures == len(companies) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
