"""Store full articles about each company: the opening paragraphs that name it,
plus founders and founding year when the article states them.

Usage: SUPABASE_DB_URL=... python fetchers/fetch_articles.py [slug ...]
       python fetchers/fetch_articles.py --dry-run N [SHARD SHARDS]   # no database

A scheduled run first reads today's full-text feeds (YourStory, Inc42) for every
company, then searches Inc42's archive company by company, never searched
first, then the oldest, each at most every 14 days, until BUDGET_MINUTES
(default 15) runs out. No AI: build_funding.py reads the leads afterwards.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from intel.articles import feed_articles, founding_facts, inc42_search, match  # noqa: E402
from intel.claims import Claim, ClaimRejected, check_claim  # noqa: E402
from intel.refresh import Budget, read_companies  # noqa: E402

TASK = "articles"
FACT_FIELDS = ["news_founded", "news_founder"]


def known_identity(db, company_id: int) -> tuple[list[str], list[str]]:
    """Legal names and founder names other sources stored, used to tell namesakes apart."""
    rows = db.execute(
        """select field, value from claims where company_id = %s and superseded_by is null and value is not null
           and field in ('legal_name', 'ld_legal_name', 'founders', 'ld_founder', 'wd_founder', 'wp_founder')""",
        (company_id,)).fetchall()
    return ([v for f, v in rows if "legal" in f], [v for f, v in rows if "legal" not in f])


def save_matches(db, company_id: int, c: dict, matches) -> int:
    new = 0
    for m in matches:
        a = m.article
        new += db.execute(
            """insert into news_items (company_id, title, url, outlet, published_at, category, amount, lead, entity_check)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
               on conflict (company_id, url) do update set lead = excluded.lead, entity_check = excluded.entity_check""",
            (company_id, a.title, a.url, a.outlet, a.published_at, m.category, m.amount, m.lead, m.evidence)).rowcount
    return new


def founding_claims(c: dict, matches) -> list[tuple[Claim, object]]:
    """Reported founded/founder claims from the newest article that states them."""
    for m in sorted(matches, key=lambda m: m.article.published_at or 0, reverse=True):
        facts = founding_facts(m.lead, c["name"])
        out = []
        for field, value, quote in facts:
            cl = Claim(company=c["slug"], field=field, value=value, label="reported", extraction_method="rule:article",
                       source_url=m.article.url, source_name=m.article.outlet, quote=quote)
            try:
                out.append((check_claim(cl, m.lead, subject=c["name"]), m.article))
            except ClaimRejected:
                pass
        if out:
            return out
    return []


def store_facts(db, company_id: int, facts) -> None:
    if not facts:
        return
    with db.transaction():
        new_ids = []
        for cl, a in facts:
            sid = db.execute(
                """insert into sources (url, source_name, published_at, retrieved_at) values (%s, %s, %s, now())
                   on conflict (url) do update set retrieved_at = now() returning id""",
                (cl.source_url, cl.source_name, a.published_at.date() if a.published_at else None)).fetchone()[0]
            new_ids.append(db.execute(
                """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
                   values (%s,%s,%s,'reported',%s,%s,%s,%s) returning id""",
                (company_id, cl.field, cl.value, sid, cl.quote, cl.extraction_method, cl.stale_after)).fetchone()[0])
        db.execute(
            """update claims o set superseded_by = coalesce(
                 (select min(n.id) from claims n where n.id = any(%s) and n.field = o.field), o.id)
               where o.company_id = %s and o.field = any(%s) and o.superseded_by is null and not (o.id = any(%s))""",
            (new_ids, company_id, FACT_FIELDS, new_ids))


def describe(c, matches, facts) -> str:
    cats = {}
    for m in matches:
        cats[m.category] = cats.get(m.category, 0) + 1
    ev = sum(1 for m in matches if m.evidence)
    f = "; ".join(f"{cl.field}={cl.value}" for cl, _ in facts)
    return f"{c['name']}: {len(matches)} articles {cats}" + (f", {ev} with identity evidence" if ev else "") + (f", {f}" if f else "")


def dry_run(args: list[str]) -> int:
    rows = read_companies()
    if len(args) >= 3:
        rows = rows[int(args[1])::int(args[2])]
    rows = rows[: int(args[0])] if args else rows
    totals = {"companies": 0, "with_articles": 0, "articles": 0, "funding_articles": 0, "with_founding": 0}
    for c in rows:
        try:
            arts = inc42_search(c["name"], pages=1)
        except Exception as e:  # noqa: BLE001
            print(f"FAIL {c['name']}: {e}")
            continue
        matches = [m for a in arts if (m := match(a, c["name"], c["website"], [], []))]
        facts = founding_claims(c, matches)
        print(f"ok   {describe(c, matches, facts)}  (of {len(arts)} search hits)", flush=True)
        totals["companies"] += 1
        totals["with_articles"] += bool(matches)
        totals["articles"] += len(matches)
        totals["funding_articles"] += sum(m.category == "funding" for m in matches)
        totals["with_founding"] += bool(facts)
        time.sleep(1)
    print("\nTOTALS " + ", ".join(f"{k}: {v}" for k, v in totals.items()))
    return 0


def main(only: list[str]) -> int:
    import psycopg

    from intel.refresh import due, mark, upsert_companies

    rows = {c["slug"]: c for c in read_companies(only or None)}
    budget = Budget(0 if only else float(os.environ.get("BUDGET_MINUTES") or 15))
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        if not only:   # today's stories, every company at once
            arts = feed_articles()
            got = 0
            for slug, c in rows.items():
                ms = [m for a in arts if (m := match(a, c["name"], c["website"], *known_identity(db, ids[slug])))]
                if ms:
                    with db.transaction():
                        got += save_matches(db, ids[slug], c, ms)
            print(f"feeds: {len(arts)} stories, {got} saved for tracked companies")
        order = list(rows) if only else due(db, TASK, ids, timedelta(days=14))
        print(f"{len(order)} companies due for an Inc42 archive search")
        for slug in order:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            c = rows[slug]
            try:
                arts = inc42_search(c["name"])
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                mark(db, ids[slug], TASK, f"failed: {e}")
                continue
            ms = [m for a in arts if (m := match(a, c["name"], c["website"], *known_identity(db, ids[slug])))]
            with db.transaction():
                new = save_matches(db, ids[slug], c, ms)
            facts = founding_claims(c, ms)
            store_facts(db, ids[slug], facts)
            line = describe(c, ms, facts)
            mark(db, ids[slug], TASK, f"{len(ms)} articles, {new} new")
            print(f"ok   {line}")
            time.sleep(1)
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(dry_run(a[1:]) if a[:1] == ["--dry-run"] else main(a))
