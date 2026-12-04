"""Check and publish AI results that visitors made with their own AI key
(Anthropic, OpenAI or Gemini).

Usage: SUPABASE_DB_URL=... python fetchers/accept_contributions.py [max]
No AI key is needed here: the model already ran in the visitor's browser.
For each pending contribution, oldest first:
  profile       fetch the company's own pages ourselves, keep only items whose
                quote is on a page and whose every word is in its quote, then
                save them like our own profile run would (old claims superseded).
                Skipped if the company already got an AI profile in the last week.
  job_analysis  check against the posting text in our database, the same way.
                Skipped if the posting's current text is already analysed.
  funding       check against the funding headlines in our database, with
                the same amount, round and investor checks as our own run.
                Skipped if no headline is newer than the last funding check.
Only the newest pending contribution per company or job is used; older ones
are skipped, so a flood of submissions for one target costs one check.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from analyse_jobs import store_analysis  # noqa: E402
from build_funding import check_items, funding_news, store_funding  # noqa: E402
from build_profiles import store_profile  # noqa: E402
from intel import contributions  # noqa: E402
from intel.claims import ClaimRejected  # noqa: E402
from intel.jobmatch import description_hash  # noqa: E402
from intel.pages import fetch_company_pages  # noqa: E402
from intel.refresh import read_companies, upsert_companies  # noqa: E402


def finish(db, cid, status, kept=None, rejected=None, note=None):
    db.execute("""update ai_contributions set status = %s, kept = %s, rejected = %s, note = %s, processed_at = now()
                  where id = %s""", (status, kept, rejected, (note or "")[:500] or None, cid))
    db.commit()
    print(f"{status:9} {cid} {note or ''}")


def do_profile(db, cid, slug: str, model: str, result) -> None:
    rows = read_companies([slug])
    if not rows:
        return finish(db, cid, "rejected", note="Not a company we cover.")
    c = rows[0]
    company_id = upsert_companies(db, [c])[slug]
    recent = db.execute("""select 1 from refresh_log where company_id = %s and task = 'profile' and outcome = 'ok'
                           and checked_at > now() - interval '7 days'""", (company_id,)).fetchone()
    if recent:
        return finish(db, cid, "skipped", note="This company's profile was built in the last week.")
    pages = fetch_company_pages(c["website"])
    if not pages:
        return finish(db, cid, "rejected", note="We couldn't read the company's pages to check the result.")
    kept, rejected = contributions.profile_claims(slug, c["name"], pages, result, model)
    facts = sum(1 for k in kept if k.label != "unavailable")
    if not facts:
        return finish(db, cid, "rejected", 0, len(rejected), "No item passed the quote check.")
    store_profile(db, company_id, kept, pages)
    for r in rejected:
        print(f"       - {r}")
    finish(db, cid, "accepted", facts, len(rejected))


def do_job(db, cid, job_id: int, model: str, result) -> None:
    row = db.execute("""select j.description_text, a.description_hash from jobs j
                        left join job_analyses a on a.job_id = j.id
                        where j.id = %s and j.closed_at is null""", (job_id,)).fetchone()
    if not row or not row[0]:
        return finish(db, cid, "rejected", note="No open posting with text to check against.")
    desc, done_hash = row
    if done_hash == description_hash(desc):
        return finish(db, cid, "skipped", note="This posting is already analysed.")
    try:
        clean, rejected = contributions.job_analysis(result, desc)
    except ClaimRejected as e:
        return finish(db, cid, "rejected", note=str(e))
    if not clean["skills"] and not clean["responsibilities"]:
        return finish(db, cid, "rejected", 0, rejected, "No item passed the quote check.")
    with db.transaction():
        store_analysis(db, job_id, desc, clean, rejected, f"{model}:{contributions.VISITOR}")
    finish(db, cid, "accepted", len(clean["skills"]) + len(clean["responsibilities"]), rejected)


def do_funding(db, cid, slug: str, model: str, result) -> None:
    row = db.execute("select id from companies where slug = %s", (slug,)).fetchone()
    if not row:
        return finish(db, cid, "rejected", note="Not a company we cover.")
    company_id = row[0]
    news = funding_news(db, company_id)
    if not news:
        return finish(db, cid, "rejected", note="We hold no funding headlines for this company.")
    last = db.execute("select checked_at from refresh_log where company_id = %s and task = 'funding'",
                      (company_id,)).fetchone()
    newest = db.execute("""select max(retrieved_at) from news_items where company_id = %s and not hidden
                           and category in ('funding', 'financials', 'acquisition')""", (company_id,)).fetchone()[0]
    if last and newest and last[0] >= newest:
        return finish(db, cid, "skipped", note="Its funding headlines were already read.")
    try:
        lined_up, rows = contributions.funding_rows(result, news)
    except ClaimRejected as e:
        return finish(db, cid, "rejected", note=str(e))
    kept, rejected = check_items(lined_up, rows)
    store_funding(db, company_id, kept, f"llm:{model}:{contributions.VISITOR}+headline")
    finish(db, cid, "accepted", len(kept), len(rejected) + len(_items(result)) - len(lined_up["items"]))


def _items(result) -> list:
    items = result.get("items") if isinstance(result, dict) else None
    return items if isinstance(items, list) else []


def main(limit: int = 30) -> int:
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        # Older duplicates for the same target are superseded by the newest one.
        db.execute("""update ai_contributions o set status = 'skipped', note = 'A newer result for the same page was sent.',
                      processed_at = now()
                      where o.status = 'pending' and exists (
                        select 1 from ai_contributions n where n.status = 'pending' and n.kind = o.kind
                          and n.company_slug is not distinct from o.company_slug and n.job_id is not distinct from o.job_id
                          and n.created_at > o.created_at)""")
        db.commit()
        pending = db.execute("""select id, kind, company_slug, job_id, model, result from ai_contributions
                                where status = 'pending' order by created_at limit %s""", (limit,)).fetchall()
        print(f"{len(pending)} pending contributions")
        for cid, kind, slug, job_id, model, result in pending:
            model = contributions.valid_model(model)
            try:
                if not model:
                    finish(db, cid, "rejected", note="Unknown model name.")
                elif kind == "profile":
                    do_profile(db, cid, slug, model, result)
                elif kind == "funding":
                    do_funding(db, cid, slug, model, result)
                else:
                    do_job(db, cid, job_id, model, result)
            except Exception as e:  # noqa: BLE001
                db.rollback()
                finish(db, cid, "rejected", note=f"Checking failed: {str(e)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 30))
