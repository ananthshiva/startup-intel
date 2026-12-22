"""The intel service: gather everything we can about one company, from every
source, in an order where each step can use what the earlier ones found.

  1. site facts      its own site, by rule: CIN, legal name, schema.org founders, profile links
  2. wikidata        Wikidata and Wikipedia, matched by its website
  3. jobs            its public ATS board, if it has one
  4. news            Google News headlines
  5. articles        full Inc42 and YourStory articles; names that are ordinary words are
                     checked against the legal name and founders from steps 1-2
  6. profile         AI reading of its site: what it sells, customers, products (1 Gemini call)
  7. funding         AI reading of funding headlines and article openings (1 Gemini call)
  8. web search      LinkedIn and Crunchbase search results: team size, HQ, funding (1 search)

Each run is recorded in intel_runs with what every step did and how complete
the brief is afterwards.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/gather.py [slug ...]

With no slugs it picks, up to MAX_COMPANIES (default 10, about what the
Gemini free tier allows in a day) within BUDGET_MINUTES (default 60):
  1. companies people added from the extension that have no run yet,
  2. companies with no run yet, in data/companies.csv order (discovery's order),
  3. the companies whose last run is oldest, once it is over REFRESH_DAYS (default 30) old.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
import build_funding  # noqa: E402
import build_profiles  # noqa: E402
import fetch_articles  # noqa: E402
import fetch_jobs  # noqa: E402
import fetch_news  # noqa: E402
import fetch_sitefacts  # noqa: E402
import fetch_websearch  # noqa: E402
import fetch_wikidata  # noqa: E402
from intel.coverage import coverage  # noqa: E402
from intel.refresh import Budget, read_companies, upsert_companies  # noqa: E402

AI = bool(os.environ.get("GEMINI_API_KEY"))
STEPS = [
    ("site facts", fetch_sitefacts.main),
    ("wikidata", fetch_wikidata.main),
    ("jobs", fetch_jobs.main),
    ("news", fetch_news.main),
    ("articles", fetch_articles.main),
    ("profile", build_profiles.main if AI else (lambda s: build_profiles.main(s, ai=False))),
    ("funding", build_funding.main),
    ("web search", fetch_websearch.main),
]


def report(db, company_id: int, has_board: bool) -> tuple[dict, float]:
    claims = db.execute("""select field, label::text from claims where company_id = %s and superseded_by is null
                           and value is not null""", (company_id,)).fetchall()
    news = db.execute("select count(*) from news_items where company_id = %s and not hidden", (company_id,)).fetchone()[0]
    jobs = db.execute("select count(*) from jobs where company_id = %s and closed_at is null", (company_id,)).fetchone()[0]
    return coverage(claims, news, jobs, has_board)


# AI steps and the refresh_log task each one records when it actually ran.
AI_TASKS = {"profile": "profile", "funding": "funding", "web search": "websearch"}


class QuotaUsedUp(Exception):
    pass


def ran(db, company_id: int, task: str, since) -> bool:
    db.commit()
    return bool(db.execute("select 1 from refresh_log where company_id = %s and task = %s and checked_at >= %s",
                           (company_id, task, since)).fetchone())


def has_funding_news(db, company_id: int) -> bool:
    return bool(db.execute("""select 1 from news_items where company_id = %s and not hidden
                              and category in ('funding', 'financials', 'acquisition') limit 1""", (company_id,)).fetchone())


def gather(db, c: dict, company_id: int, reason: str) -> float:
    """Run every step for one company and record the run. Returns its score.
    Raises QuotaUsedUp, after recording the run as incomplete, when an AI step
    couldn't run because the free Gemini quota is used up."""
    run_id = db.execute("insert into intel_runs (company_id, reason) values (%s, %s) returning id",
                        (company_id, reason)).fetchone()[0]
    db.commit()
    steps = []
    quota = False
    started = db.execute("select started_at from intel_runs where id = %s", (run_id,)).fetchone()[0]
    print(f"=== {c['name']} ({reason})", flush=True)
    for name, step in STEPS:
        if name == "jobs" and not c.get("ats"):
            continue
        if name in ("funding", "web search") and not AI:
            continue
        t = time.monotonic()
        try:
            step([c["slug"]])
            steps.append({"step": name, "ok": True, "seconds": round(time.monotonic() - t, 1), "error": None})
        except Exception as e:  # noqa: BLE001  one source failing never stops the others
            traceback.print_exc(limit=2)
            steps.append({"step": name, "ok": False, "seconds": round(time.monotonic() - t, 1), "error": str(e)[:300]})
            continue
        task = AI_TASKS.get(name)
        if task and AI and not ran(db, company_id, task, started) and not (name == "funding" and not has_funding_news(db, company_id)):
            steps[-1].update(ok=False, error="not run: Gemini quota used up or the call failed")
            if name == "profile":          # the core AI step: stop, and take this company first next time
                quota = True
                break
            # Funding and web search have their own limits (search grounding may not be on the
            # project's plan at all): record the gap in coverage and carry on.
    cov, score = report(db, company_id, bool(c.get("ats")))
    db.execute("""update intel_runs set finished_at = now(), steps = %s, coverage = %s, score = %s, complete = %s
                  where id = %s""", (json.dumps(steps), json.dumps(cov), score, not quota, run_id))
    db.commit()
    if quota:
        print(f"--- {c['name']}: stopped partway, the AI quota is used up; it goes first next time", flush=True)
        raise QuotaUsedUp()
    missing = [k for k, v in cov.items() if not v]
    print(f"--- {c['name']}: {round(score * 100)}% complete" + (f"; missing {', '.join(missing)}" if missing else ""),
          flush=True)
    return score


def queue(db, rows: dict[str, dict], ids: dict[str, int], refresh_days: int) -> list[tuple[str, str]]:
    """(slug, reason) in the order the gatherer should take them."""
    # Only complete runs count: a run cut short by the quota is taken again first.
    last = dict(db.execute("""select company_id, max(started_at) from intel_runs where complete
                              group by company_id""").fetchall())
    requested = [r[0] for r in db.execute(
        """select company_slug from company_requests where status = 'added' and company_slug is not null
           order by processed_at""").fetchall()]
    out, seen = [], set()
    for slug in requested:
        if slug in ids and ids[slug] not in last and slug not in seen:
            out.append((slug, "requested"))
            seen.add(slug)
    for slug in rows:                       # data/companies.csv order
        if ids[slug] not in last and slug not in seen:
            out.append((slug, "new"))
            seen.add(slug)
    now = db.execute("select now()").fetchone()[0]
    stale = sorted((s for s in rows if ids[s] in last and (now - last[ids[s]]).days >= refresh_days),
                   key=lambda s: last[ids[s]])
    out += [(s, "refresh") for s in stale]
    return out


def main(only: list[str]) -> int:
    rows = {c["slug"]: c for c in read_companies(only or None)}
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        if only:
            for slug in rows:
                try:
                    gather(db, rows[slug], ids[slug], "manual")
                except QuotaUsedUp:
                    break
            return 0
        cap = int(os.environ.get("MAX_COMPANIES") or 10)
        budget = Budget(float(os.environ.get("BUDGET_MINUTES") or 60))
        todo = queue(db, rows, ids, int(os.environ.get("REFRESH_DAYS") or 30))
        counts = {r: sum(1 for _, x in todo if x == r) for r in ("requested", "new", "refresh")}
        print(f"queue: {counts}; gathering up to {cap}")
        for slug, reason in todo[:cap]:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            try:
                gather(db, rows[slug], ids[slug], reason)
            except QuotaUsedUp:
                print("stopping: the free Gemini quota is used up for today")
                break
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
