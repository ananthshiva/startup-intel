"""Analyse open jobs that are new or whose posting changed.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/analyse_jobs.py [max_jobs]
Jobs are sent to Gemini five at a time to stay within free-tier limits.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).parent))
from intel import gemini  # noqa: E402
from intel.jobmatch import SCHEMA, build_prompt, check_analysis, description_hash  # noqa: E402

BATCH = 5


def store_analysis(db, job_id: int, desc: str, clean: dict, rejected: int, model: str) -> None:
    db.execute(
        """insert into job_analyses (job_id, description_hash, skills, experience, responsibilities, rejected, model)
           values (%s,%s,%s,%s,%s,%s,%s)
           on conflict (job_id) do update set description_hash = excluded.description_hash,
             skills = excluded.skills, experience = excluded.experience,
             responsibilities = excluded.responsibilities, rejected = excluded.rejected,
             model = excluded.model, analysed_at = now()""",
        (job_id, description_hash(desc), Jsonb(clean["skills"]),
         Jsonb(clean["experience"]) if clean["experience"] else None,
         Jsonb(clean["responsibilities"]), rejected, model))


def main(max_jobs: int) -> int:
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        rows = db.execute(
            """select j.id, j.title, j.description_text from jobs j
               left join job_analyses a on a.job_id = j.id
               where j.closed_at is null and coalesce(j.description_text, '') <> ''
                 and (a.job_id is null or a.description_hash <> encode(sha256(convert_to(j.description_text, 'UTF8')), 'hex'))
               order by j.first_seen_at desc limit %s""", (max_jobs,)).fetchall()
        print(f"{len(rows)} jobs to analyse")
        done = failed = 0
        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            numbered = [(n, title, desc) for n, (_, title, desc) in enumerate(batch)]
            try:
                result = gemini.generate_json(build_prompt(numbered), SCHEMA)
            except Exception as e:  # noqa: BLE001
                failed += len(batch)
                print(f"FAIL batch {i // BATCH}: {e}")
                continue
            by_n = {a.get("job"): a for a in result.get("analyses") or []}
            with db.transaction():
                for n, (job_id, title, desc) in enumerate(batch):
                    raw = by_n.get(n)
                    if raw is None:
                        failed += 1
                        print(f"  missing analysis for {title!r}")
                        continue
                    clean, rejected = check_analysis(raw, desc)
                    store_analysis(db, job_id, desc, clean, rejected, gemini.MODEL)
                    done += 1
                    print(f"  ok {title[:60]!r}: {len(clean['skills'])} skills, {rejected} rejected")
            time.sleep(6)
        print(f"analysed {done}, failed {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 100))
