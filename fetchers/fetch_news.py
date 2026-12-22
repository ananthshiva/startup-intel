"""Pull recent headlines for each company from Google News RSS.

Usage: SUPABASE_DB_URL=... python fetchers/fetch_news.py [slug ...]

Covers every tracked company, least recently checked first, each at most every
3 days, until BUDGET_MINUTES (default 6) runs out; the next run carries on.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel.news import fetch_feed, names_company, parse_feed  # noqa: E402
from intel.refresh import Budget, due, mark, read_companies, upsert_companies  # noqa: E402


def main(only: list[str] | None = None) -> int:
    """Named companies are fetched now, whatever their last check."""
    rows = {c["slug"]: c for c in read_companies(only or None)}
    budget = Budget(0 if only else float(os.environ.get("BUDGET_MINUTES") or 6))
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        for slug in list(rows) if only else due(db, "news", ids, timedelta(days=3)):
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            c, row = rows[slug], (ids[slug],)
            try:
                items = parse_feed(fetch_feed(c["name"], c.get("news_query") or None), c["name"])
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                mark(db, row[0], "news", f"failed: {e}")
                continue
            new = 0
            with db.transaction():
                for n in items:
                    new += db.execute(
                        """insert into news_items (company_id, title, url, outlet, published_at, category, amount)
                           values (%s,%s,%s,%s,%s,%s,%s) on conflict (company_id, url) do nothing""",
                        (row[0], n.title, n.url, n.outlet, n.published_at, n.category, n.amount)).rowcount
                # Re-apply the current filter to stored headlines and hide misses.
                # Articles matched on their text (lead is set) were checked when they were stored.
                stored = db.execute("select id, title from news_items where company_id = %s and not hidden and lead is null",
                                    (row[0],)).fetchall()
                bad = [i for i, t in stored if not names_company(t, c["name"])]
                if bad:
                    db.execute("update news_items set hidden = true where id = any(%s)", (bad,))
            mark(db, row[0], "news", "ok")
            cats = {}
            for n in items:
                cats[n.category] = cats.get(n.category, 0) + 1
            print(f"ok   {c['name']}: {len(items)} headlines ({new} new, {len(bad)} hidden) {cats}")
            time.sleep(2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
