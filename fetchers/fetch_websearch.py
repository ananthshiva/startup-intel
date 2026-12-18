"""Store team size, headquarters, founding year and funding from Google search
snippets of each company's LinkedIn and Crunchbase pages (see intel/websearch.py).

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/fetch_websearch.py [slug ...]
       GEMINI_API_KEY=... python fetchers/fetch_websearch.py --dry-run slug ...   # no database: print what it finds

Search grounding has a small free allowance, so a scheduled run makes at most
MAX_SEARCHES (default 20) searches: companies no source gives a team size for
first, then the rest, each at most every 90 days. Stops at the first sign the
quota is used up.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from intel import gemini  # noqa: E402
from intel.claims import Claim, ClaimRejected, check_claim  # noqa: E402
from intel.refresh import Budget, due, mark, read_companies, upsert_companies  # noqa: E402
from intel.websearch import FIELDS, METHOD_NOTE, SITES, agreement, build_prompt, facts, resolve, search  # noqa: E402

TASK = "websearch"
FOUNDED_FIELDS = {"founded": "the company's site", "ld_founded": "the company's site", "wd_founded": "Wikidata",
                  "wp_founded": "Wikipedia", "news_founded": "news articles"}


def other_founded(db, company_id: int) -> dict[str, list[str]]:
    rows = db.execute("""select field, value from claims where company_id = %s and superseded_by is null
                         and value is not null and field = any(%s)""", (company_id, list(FOUNDED_FIELDS))).fetchall()
    out: dict[str, list[str]] = {}
    for f, v in rows:
        out.setdefault(FOUNDED_FIELDS[f], []).append(v)
    cin = db.execute("select value from claims where company_id = %s and field = 'cin' and superseded_by is null",
                     (company_id,)).fetchone()
    if cin and len(cin[0]) == 21:
        out["its CIN (year of incorporation)"] = [cin[0][8:12]]
    return out


def lacking_team_size_first(db, order: list[str], ids: dict[str, int]) -> list[str]:
    have = {r[0] for r in db.execute(
        """select distinct company_id from claims where superseded_by is null and value is not null
           and field in ('team_size', 'ld_employees', 'wd_employees', 'wp_employees')""").fetchall()}
    return sorted(order, key=lambda s: ids[s] in have)    # stable: keeps the stalest-first order within each group


def store(db, company_id: int, claims: list[Claim]) -> None:
    with db.transaction():
        new_ids = []
        for cl in claims:
            sid = db.execute(
                """insert into sources (url, source_name, retrieved_at) values (%s, %s, now())
                   on conflict (url) do update set retrieved_at = now() returning id""",
                (cl.source_url, cl.source_name)).fetchone()[0]
            new_ids.append(db.execute(
                """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, method_note, stale_after)
                   values (%s,%s,%s,'reported',%s,%s,%s,%s,%s) returning id""",
                (company_id, cl.field, cl.value, sid, cl.quote, cl.extraction_method, cl.method_note,
                 cl.stale_after)).fetchone()[0])
        db.execute(
            """update claims o set superseded_by = coalesce(
                 (select min(n.id) from claims n where n.id = any(%s) and n.field = o.field), o.id)
               where o.company_id = %s and o.field = any(%s) and o.superseded_by is null and not (o.id = any(%s))""",
            (new_ids, company_id, list(FIELDS), new_ids))


def main(only: list[str]) -> int:
    if not os.environ.get("GEMINI_API_KEY"):
        print("no GEMINI_API_KEY; skipping web search")
        return 0
    rows = {c["slug"]: c for c in read_companies(only or None)}
    cap = len(rows) if only else int(os.environ.get("MAX_SEARCHES") or 20)
    budget = Budget(0 if only else float(os.environ.get("BUDGET_MINUTES") or 15))
    import psycopg

    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        order = list(rows) if only else lacking_team_size_first(db, due(db, TASK, ids, timedelta(days=90)), ids)
        print(f"{len(order)} companies due for a web search; doing up to {cap}")
        for slug in order[:cap]:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            c, cid = rows[slug], ids[slug]
            try:
                g = search(build_prompt(c["name"], c["website"]))
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                if gemini.quota_exhausted(e):
                    print("search quota used up for now; stopping")
                    break
                mark(db, cid, TASK, f"failed: {e}")
                continue
            if not g.chunks:   # no search results today: keep what we had
                print(f"skip {c['name']}: the search returned no results")
                mark(db, cid, TASK, "no search results")
                continue
            kept, dropped = facts(g)
            others = other_founded(db, cid)
            claims = []
            for f in kept:
                note = METHOD_NOTE + (f" {agreement(f, others).capitalize()}." if agreement(f, others) else "")
                cl = Claim(company=slug, field=f.field, value=f.value, label="reported",
                           extraction_method=f"llm:{g.model}+google-search", source_url=resolve(f.uri),
                           source_name=f"{SITES[f.site]} (Google search result)", quote=f.quote, method_note=note)
                try:
                    claims.append(check_claim(cl))
                except ClaimRejected as e:
                    dropped.append(f"{f.field} {f.value!r}: {e}")
            store(db, cid, claims)
            mark(db, cid, TASK, f"{len(claims)} facts, {len(dropped)} dropped")
            print(f"ok   {c['name']}: " + (", ".join(f"{cl.field}={cl.value!r}" for cl in claims) or "nothing kept")
                  + (f" ({len(g.chunks)} results)" if g.chunks else " (no search results)"))
            for d in dropped[:5]:
                print(f"       - {d}")
            time.sleep(6)
    return 0


def dry_run(slugs: list[str]) -> int:
    for c in read_companies(slugs):
        print(f"searching {c['name']} ...", flush=True)
        try:
            g = search(build_prompt(c["name"], c["website"]))
        except Exception as e:  # noqa: BLE001
            print(f"FAIL {c['name']}: {e}")
            continue
        kept, dropped = facts(g)
        print(f"ok   {c['name']} ({g.model}, {len(g.chunks)} results: {', '.join(ch.get('title', '?') for ch in g.chunks)})")
        for f in kept:
            print(f"       + {f.field} = {f.value!r}  [{f.site}] {resolve(f.uri)}")
        for d in dropped:
            print(f"       - {d}")
        print("       answer: " + g.text.replace("\n", " | ")[:400])
        time.sleep(6)
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(dry_run(a[1:]) if a[:1] == ["--dry-run"] else main(a))
