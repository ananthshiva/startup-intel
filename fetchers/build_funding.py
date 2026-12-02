"""Turn funding headlines into Reported funding-round claims.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/build_funding.py
Re-run safe: previous funding claims for a company are superseded.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel import gemini  # noqa: E402
from intel.funding import SCHEMA, build_prompt, check_item, round_text  # noqa: E402

FIELD = "funding_round"


def main(only: list[str] | None = None) -> int:
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        companies = db.execute("select id, name from companies where %s::text[] is null or slug = any(%s) order by name",
                               (only or None, only or None)).fetchall()
        for company_id, name in companies:
            news = db.execute(
                """select title, url, outlet, published_at from news_items
                   where company_id = %s and not hidden and category in ('funding', 'financials', 'acquisition')
                   order by published_at desc nulls last limit 60""", (company_id,)).fetchall()
            if not news:
                print(f"skip {name}: no funding headlines")
                continue
            try:
                result = gemini.generate_json(build_prompt(name, [n[0] for n in news]), SCHEMA)
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {name}: {e}")
                continue
            kept, rejected = [], []
            for item in result.get("items") or []:
                i = item.get("headline")
                if not isinstance(i, int) or not 0 <= i < len(news):
                    continue
                clean, why = check_item(item, news[i][0])
                if clean:
                    kept.append((clean, news[i]))
                elif why:
                    rejected.append(f"{news[i][0][:70]!r}: {why}")
            with db.transaction():
                new_ids = []
                for r, (title, url, outlet, published) in kept:
                    sid = db.execute(
                        """insert into sources (url, source_name, published_at, retrieved_at) values (%s, %s, %s, now())
                           on conflict (url) do update set retrieved_at = now(), published_at = excluded.published_at
                           returning id""", (url, outlet or "News", published.date() if published else None)).fetchone()[0]
                    new_ids.append(db.execute(
                        """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
                           values (%s, %s, %s, 'reported', %s, %s, %s, now() + interval '183 days') returning id""",
                        (company_id, FIELD, round_text(r), sid, title, f"llm:{gemini.MODEL}+headline")).fetchone()[0])
                db.execute(
                    """update claims set superseded_by = id
                       where company_id = %s and field = %s and superseded_by is null and not (id = any(%s))""",
                    (company_id, FIELD, new_ids))
            print(f"ok   {name}: {len(news)} headlines, {len(kept)} rounds kept, {len(rejected)} rejected")
            for r in rejected[:5]:
                print(f"       - {r}")
            time.sleep(6)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
