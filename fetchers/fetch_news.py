"""Pull recent headlines for each company from Google News RSS.

Usage: SUPABASE_DB_URL=... python fetchers/fetch_news.py
"""

from __future__ import annotations

import csv
import os
import sys
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel.news import fetch_feed, names_company, parse_feed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main(only: list[str] | None = None) -> int:
    companies = [c for c in csv.DictReader(open(ROOT / "data/companies.csv", encoding="utf-8"))
                 if not only or c["slug"] in only]
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        for c in companies:
            row = db.execute("select id from companies where slug = %s", (c["slug"],)).fetchone()
            if not row:
                continue
            try:
                items = parse_feed(fetch_feed(c["name"], c.get("news_query") or None), c["name"])
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                continue
            new = 0
            with db.transaction():
                for n in items:
                    new += db.execute(
                        """insert into news_items (company_id, title, url, outlet, published_at, category, amount)
                           values (%s,%s,%s,%s,%s,%s,%s) on conflict (company_id, url) do nothing""",
                        (row[0], n.title, n.url, n.outlet, n.published_at, n.category, n.amount)).rowcount
                # Re-apply the current filter to stored headlines and hide misses.
                stored = db.execute("select id, title from news_items where company_id = %s and not hidden",
                                    (row[0],)).fetchall()
                bad = [i for i, t in stored if not names_company(t, c["name"])]
                if bad:
                    db.execute("update news_items set hidden = true where id = any(%s)", (bad,))
            cats = {}
            for n in items:
                cats[n.category] = cats.get(n.category, 0) + 1
            print(f"ok   {c['name']}: {len(items)} headlines ({new} new, {len(bad)} hidden) {cats}")
            time.sleep(3)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
