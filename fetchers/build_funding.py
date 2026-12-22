"""Turn funding headlines into Reported funding-round claims.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/build_funding.py [slug ...]
Re-run safe: previous funding claims for a company are superseded.

Covers every tracked company with funding headlines, but only re-reads a
company when it has a headline newer than its last check, so ~1,000 companies
fit the Gemini free tier. Stops after MAX_COMPANIES (default 10) Gemini calls,
at BUDGET_MINUTES (default 5), or when the free tier's quota is used up.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel import gemini  # noqa: E402
from intel.funding import SCHEMA, build_prompt, check_item, quote_for, round_text  # noqa: E402
from intel.refresh import Budget, mark  # noqa: E402

FIELD = "funding_round"


def funding_news(db, company_id: int) -> list[tuple]:
    """(title, url, outlet, published_at, lead) of the company's funding-related news, newest first.
    Items with an article opening come first among same-day duplicates, since they say more."""
    return db.execute(
        """select title, url, outlet, published_at, lead from news_items
           where company_id = %s and not hidden and category in ('funding', 'financials', 'acquisition')
           order by published_at desc nulls last, lead is null limit 60""", (company_id,)).fetchall()


def check_items(result, news: list[tuple]) -> tuple[list, list[str]]:
    """Checked rounds as (round, news row), and the reasons others were dropped."""
    kept, rejected = [], []
    for item in (result.get("items") if isinstance(result, dict) else None) or []:
        i = item.get("headline") if isinstance(item, dict) else None
        if not isinstance(i, int) or not 0 <= i < len(news):
            continue
        title, lead = news[i][0], news[i][4]
        clean, why = check_item(item, title + ("\n" + lead if lead else ""))
        if clean:
            kept.append((clean, news[i], quote_for(clean, title, lead)))
        elif why:
            rejected.append(f"{news[i][0][:70]!r}: {why}")
    return kept, rejected


def store_funding(db, company_id: int, kept: list, method: str) -> None:
    """Save checked rounds as Reported claims, superseding the company's earlier ones, and note the check."""
    with db.transaction():
        new_ids = []
        for r, (title, url, outlet, published, _lead), quote in kept:
            sid = db.execute(
                """insert into sources (url, source_name, published_at, retrieved_at) values (%s, %s, %s, now())
                   on conflict (url) do update set retrieved_at = now(), published_at = excluded.published_at
                   returning id""", (url, outlet or "News", published.date() if published else None)).fetchone()[0]
            new_ids.append(db.execute(
                """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
                   values (%s, %s, %s, 'reported', %s, %s, %s, now() + interval '183 days') returning id""",
                (company_id, FIELD, round_text(r), sid, quote, method)).fetchone()[0])
        db.execute(
            """update claims set superseded_by = id
               where company_id = %s and field = %s and superseded_by is null and not (id = any(%s))""",
            (company_id, FIELD, new_ids))
    mark(db, company_id, "funding", f"{len(kept)} rounds")


def due_companies(db) -> list[tuple[int, str]]:
    """Companies whose newest funding headline arrived after their last check.

    Never-checked companies come first, then those with the most funding
    headlines: the Gemini free tier allows only a few companies a day, so the
    ones most likely to have rounds go before the long tail of one-headline
    mentions (the queue used to run alphabetically)."""
    try:
        return db.execute(
            """select c.id, c.name from companies c
               join news_items n on n.company_id = c.id and not n.hidden
                    and n.category in ('funding', 'financials', 'acquisition')
               left join refresh_log r on r.company_id = c.id and r.task = 'funding'
               group by c.id, c.name, r.checked_at
               having r.checked_at is null or max(n.retrieved_at) > r.checked_at
               order by r.checked_at is not null, count(*) desc, max(n.retrieved_at) desc, c.name""").fetchall()
    except Exception as e:  # noqa: BLE001  (migration 0010 not applied yet)
        db.rollback()
        print(f"refresh_log unavailable, checking every company: {e}")
        return db.execute("select id, name from companies order by name").fetchall()


def main(only: list[str] | None = None) -> int:
    """Named companies are read now, whatever their last check."""
    budget = Budget(0 if only else float(os.environ.get("BUDGET_MINUTES") or 5))
    cap = len(only) if only else int(os.environ.get("MAX_COMPANIES") or 10)
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        companies = (db.execute("select id, name from companies where slug = any(%s) order by name",
                                (list(only),)).fetchall() if only else due_companies(db))
        print(f"{len(companies)} companies with new funding headlines")
        for company_id, name in companies[:cap]:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            news = funding_news(db, company_id)
            if not news:
                print(f"skip {name}: no funding headlines")
                continue
            try:
                result = gemini.generate_json(build_prompt(name, [n[0] for n in news], [n[4] for n in news]), SCHEMA)
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {name}: {e}")
                if gemini.quota_exhausted(e):
                    print("Gemini quota used up for now; stopping")
                    break
                continue
            kept, rejected = check_items(result, news)
            store_funding(db, company_id, kept, f"llm:{gemini.MODEL}+headline" + ("+article" if any(n[4] for n in news) else ""))
            print(f"ok   {name}: {len(news)} headlines, {len(kept)} rounds kept, {len(rejected)} rejected")
            for r in rejected[:5]:
                print(f"       - {r}")
            time.sleep(6)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
