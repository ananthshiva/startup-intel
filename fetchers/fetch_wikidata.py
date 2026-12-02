"""Store Reported claims from Wikidata for each company.

Usage: SUPABASE_DB_URL=... python fetchers/fetch_wikidata.py [slug ...]

Covers every tracked company: never checked first, then the least recently
checked, each at most every 14 days, until BUDGET_MINUTES (default 6) runs
out; the next run carries on.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).parent))
from intel.claims import Claim, ClaimRejected, check_claim  # noqa: E402
from intel.wikidata import company_facts, find_item, founder_ventures, venture_text  # noqa: E402
from intel import wikipedia  # noqa: E402
from intel.refresh import Budget, due, mark, read_companies, upsert_companies  # noqa: E402
FIELDS = ["wd_founded", "wd_founder", "wd_employees", "wd_investor", "wd_listed", "wd_dissolved", "wd_hq", "founder_venture",
          "wp_founder", "wp_employees", "wp_founded", "wp_revenue", "wp_net_income", "wp_key_people"]


def claims_for(slug: str, name: str, f: dict) -> list[Claim]:
    url = f"https://www.wikidata.org/wiki/{f['qid']}"
    out: list[Claim] = []

    def add(field, value, quote, note=None):
        out.append(Claim(company=slug, field=field, value=value, label="reported", extraction_method="wikidata",
                         source_url=url, source_name="Wikidata", quote=quote, method_note=note))

    if f["inception"]:
        add("wd_founded", f["inception"], f"{f['label']}: inception (P571) {f['inception']}")
    for p in f["founders"]:
        add("wd_founder", p["name"], f"{f['label']}: founded by (P112) {p['name']}")
    if f["employees"]:
        e = f["employees"]
        add("wd_employees", e["n"] + (f" (as of {e['as_of']})" if e["as_of"] else ""),
            f"{f['label']}: employees (P1128) {e['n']}" + (f", point in time {e['as_of']}" if e["as_of"] else ""))
    for i in f["investors"]:
        add("wd_investor", i, f"{f['label']}: investor (P1951) {i}")
    for x in f["exchanges"]:
        add("wd_listed", f"Listed on {x}", f"{f['label']}: stock exchange (P414) Listed on {x}")
    if f["dissolved"]:
        add("wd_dissolved", f["dissolved"], f"{f['label']}: dissolved (P576) {f['dissolved']}")
    if f["hq"]:
        add("wd_hq", f["hq"], f"{f['label']}: headquarters (P159) {f['hq']}")
    for p in f["founders"]:
        if not p["qid"]:
            continue
        for v in founder_ventures(p["qid"], f["qid"]):
            text = venture_text(p["name"], v)
            add("founder_venture", text, f"{v['name']} (Wikidata {v['qid']}): founded by (P112) {p['name']}. {text}")
        time.sleep(1)
    return out


def main(only: list[str] | None = None) -> int:
    """Named companies are checked now, whatever their last check."""
    rows = {c["slug"]: c for c in read_companies(only or None)}
    budget = Budget(0 if only else float(os.environ.get("BUDGET_MINUTES") or 6))
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        ids = upsert_companies(db, list(rows.values()))
        order = list(rows) if only else due(db, "wikidata", ids, timedelta(days=14))
        print(f"{len(order)} companies due for a Wikidata/Wikipedia check")
        for slug in order:
            if not budget.left():
                print("time budget used; the next run carries on from here")
                break
            c, row = rows[slug], (ids[slug],)
            try:
                items = find_item(c["website"])
            except Exception as e:  # noqa: BLE001
                print(f"FAIL {c['name']}: {e}")
                mark(db, row[0], "wikidata", f"failed: {e}")
                continue
            claims: list[Claim] = []
            if len(items) == 1:
                facts = company_facts(items[0])
                for cl in claims_for(c["slug"], c["name"], facts):
                    try:
                        claims.append(check_claim(cl, subject=c["name"]))
                    except ClaimRejected as e:
                        print(f"  rejected {cl.value!r}: {e}")
                note = f"{items[0]}"
            else:
                note = "no item" if not items else f"ambiguous: {', '.join(items)}"
            # Wikipedia infobox, only if the article's website is this company's.
            try:
                found = wikipedia.find_article(c["name"], c["website"], items[0] if len(items) == 1 else None)
            except Exception as e:  # noqa: BLE001
                found = None
                print(f"  wikipedia lookup failed: {e}")
            if found:
                title, box = found
                url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
                for field, value, quote in wikipedia.facts(box):
                    cl = Claim(company=c["slug"], field=field, value=value, label="reported", extraction_method="wikipedia",
                               source_url=url, source_name="Wikipedia", quote=quote)
                    try:
                        claims.append(check_claim(cl, subject=c["name"]))
                    except ClaimRejected as e:
                        print(f"  rejected {value!r}: {e}")
                note += f"; Wikipedia: {title}"
            else:
                note += "; no Wikipedia article with this website"
            with db.transaction():
                new_ids = []
                for cl in claims:
                    sid = db.execute(
                        """insert into sources (url, source_name, retrieved_at) values (%s, %s, now())
                           on conflict (url) do update set retrieved_at = now() returning id""",
                        (cl.source_url, cl.source_name)).fetchone()[0]
                    new_ids.append(db.execute(
                        """insert into claims (company_id, field, value, label, source_id, quote, extraction_method, stale_after)
                           values (%s,%s,%s,'reported',%s,%s,%s,%s) returning id""",
                        (row[0], cl.field, cl.value, sid, cl.quote, cl.extraction_method, cl.stale_after)).fetchone()[0])
                # Retire previous Wikidata claims (including ones Wikidata no longer has).
                db.execute(
                    """update claims o set superseded_by = coalesce(
                         (select min(n.id) from claims n where n.id = any(%s) and n.field = o.field), o.id)
                       where o.company_id = %s and o.field = any(%s) and o.superseded_by is null and not (o.id = any(%s))""",
                    (new_ids, row[0], FIELDS, new_ids))
            mark(db, row[0], "wikidata", note)
            print(f"ok   {c['name']}: {note}, {len(claims)} claims")
            time.sleep(2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
