"""Work through "add this company" requests filed from the browser extension.

For each pending request:
  1. find the company's own website (given on the form, else Y Combinator's
     public directory, else Wikidata's official website for an item with the
     same name, else a web search, else the domains startups usually take;
     a searched or guessed site is used only once its homepage names the
     company, see intel/findsite.py),
  2. if a company with that website or name is already covered, point to it,
  3. check it is a startup that fits (turned away only on clear public
     evidence: listed, dissolved, founded over 20 years ago, 10,000+ staff,
     or based outside India with no roles in India),
  4. otherwise probe the website for its careers page and public job board,
     add a row to data/companies.csv, sync its jobs and build its brief,
  5. look for the requested role among its jobs.
It never fetches the posting URL the request came from (often LinkedIn or
Naukri); only the company's own site, job board APIs and Wikidata.

Usage: SUPABASE_DB_URL=... GEMINI_API_KEY=... python fetchers/process_requests.py [max_requests]
The workflow then commits data/companies.csv.
"""

from __future__ import annotations

import csv
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / "expansion"))
import build_funding  # noqa: E402
import build_profiles  # noqa: E402
import fetch_jobs  # noqa: E402
import fetch_news  # noqa: E402
import fetch_wikidata  # noqa: E402
from intel import findsite, gemini, wikidata  # noqa: E402
from intel.requests import (FETCHABLE, base_domain, best_role, clean_name, fit_check, norm_name, slugify,  # noqa: E402
                            usable_website, yc_fit, yc_match)

CSV = ROOT / "data/companies.csv"
EXCLUDED = ROOT / "data/excluded.csv"   # companies reviewed by hand and turned away
UA = "startup-intel/0.1 (open-source research project)"
# Y Combinator's public company directory, as an open dataset (github.com/yc-oss/api).
YC_URL = "https://yc-oss.github.io/api/companies/all.json"
_yc: list[dict] | None = None


def yc_companies() -> list[dict]:
    global _yc
    if _yc is None:
        try:
            req = urllib.request.Request(YC_URL, headers={"User-Agent": UA})
            _yc = json.load(urllib.request.urlopen(req, timeout=60))
        except Exception as e:  # noqa: BLE001
            print(f"YC directory unavailable: {e}")
            _yc = []
    return _yc
ATS_NAMES = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby"}


def wikidata_website(name: str) -> str:
    """Official website of a Wikidata item whose label matches the name exactly (after normalising)."""
    q = urllib.parse.urlencode({"action": "wbsearchentities", "search": name, "language": "en", "type": "item",
                                "limit": 5, "format": "json"})
    req = urllib.request.Request(f"https://www.wikidata.org/w/api.php?{q}", headers={"User-Agent": UA})
    hits = json.load(urllib.request.urlopen(req, timeout=20)).get("search", [])
    ids = [h["id"] for h in hits if norm_name(h.get("label", "")) == norm_name(name)]
    if not ids:
        return ""
    q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"})
    req = urllib.request.Request(f"https://www.wikidata.org/w/api.php?{q}", headers={"User-Agent": UA})
    sites = set()
    for e in json.load(urllib.request.urlopen(req, timeout=20)).get("entities", {}).values():
        for c in e.get("claims", {}).get("P856", []):
            v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
            if v and usable_website(v):
                sites.add(usable_website(v))
    return sites.pop() if len(sites) == 1 else ""   # ambiguous: don't guess


def read_csv() -> tuple[list[str], list[dict]]:
    with open(CSV, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def append_csv(fields: list[str], row: dict) -> None:
    with open(CSV, "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=fields).writerow({k: row.get(k, "") for k in fields})


def finish(db, rid, status, slug=None, job_id=None, note=None):
    db.execute("""update company_requests set status = %s, company_slug = %s, role_job_id = %s, note = %s,
                  processed_at = now() where id = %s""", (status, slug, job_id, note, rid))
    db.commit()
    print(f"{status:10} {slug or ''} {note or ''}")


def find_role(db, slug: str, title: str | None) -> int | None:
    if not title:
        return None
    jobs = db.execute("""select j.id, j.title from jobs j join companies c on c.id = j.company_id
                         where c.slug = %s and j.closed_at is null""", (slug,)).fetchall()
    return best_role(title, jobs)


def seen_before(db, rid, rows, name, site, title) -> bool:
    """Finish the request if the company was turned away before or is already covered."""
    for x in csv.DictReader(open(EXCLUDED, encoding="utf-8")):
        if (site and base_domain(x["website"]) == site) or norm_name(x["name"]) == norm_name(name):
            finish(db, rid, "not_a_fit", note=x["reason"])
            return True
    for c in rows:
        if (site and base_domain(c["website"]) == site) or norm_name(c["name"]) == norm_name(name):
            finish(db, rid, "exists", c["slug"], find_role(db, c["slug"], title))
            return True
    return False


def process(db, req) -> None:
    rid, raw_name, website, title = req
    name, batch = clean_name(raw_name)          # "Weekday AI (YC W21)" -> "Weekday AI", "Winter 2021"
    fields, rows = read_csv()

    site = usable_website(website)
    yc = yc_match(yc_companies(), name, batch, site)
    if yc:
        name = yc["name"]                        # the company's own spelling
        site = site or usable_website(yc.get("website") or "")
    if not site:
        try:
            site = wikidata_website(name)
        except Exception as e:  # noqa: BLE001
            print(f"wikidata lookup failed for {name}: {e}")
    if seen_before(db, rid, rows, name, site, title):
        return
    if not site:
        # No public record gives it: search the web, then try the usual startup domains.
        search = gemini.search_text if os.environ.get("GEMINI_API_KEY") else None
        site, how = findsite.find_website(name, title, search)
        if site:
            print(f"found {name}'s website by {how}: {site}")
            if seen_before(db, rid, rows, name, site, title):
                return
    if not site:
        return finish(db, rid, "no_website", note=f"We searched but couldn't find a website we could confirm is {name}'s.")

    import probe_expansion  # network-heavy; imported only when needed
    probe = probe_expansion.probe({"name": name, "website": site})
    if probe.get("reachable") != "yes":
        return finish(db, rid, "no_website", note=f"{site} didn't respond to us, so we couldn't confirm it's {name}'s site.")

    # Is it a startup that fits? Wikidata is matched by official website, not name.
    facts, where = None, set()
    try:
        items = wikidata.find_item(site)
        if len(items) == 1:
            facts, where = wikidata.company_facts(items[0]), wikidata.countries(items[0])
    except Exception as e:  # noqa: BLE001
        print(f"wikidata facts failed for {site}: {e}")
    india_jobs = int(probe.get("bengaluru_jobs") or 0)
    fits, why = fit_check(facts, where, india_jobs, site, datetime.date.today().year)
    if fits and yc:
        fits, why = yc_fit(yc, india_jobs)
    if not fits:
        return finish(db, rid, "not_a_fit", note=why)

    slug = slugify(name, {c["slug"] for c in rows})
    ats = probe.get("ats") if probe.get("ats") in FETCHABLE and probe.get("api_confirmed") == "yes" else ""
    row = {"slug": slug, "name": name, "website": site, "ats": ats, "board": probe.get("slug", "") if ats else ""}
    append_csv(fields, row)
    db.execute("""insert into companies (slug, name, website) values (%s, %s, %s)
                  on conflict (slug) do nothing""", (slug, name, site))
    db.commit()

    # The brief first, so the request page can link to it as soon as possible.
    # The AI profile and funding rounds run on our own Gemini key; without one,
    # the profile is just the homepage's own description.
    ai = bool(os.environ.get("GEMINI_API_KEY"))
    profile = build_profiles.main if ai else (lambda slugs: build_profiles.main(slugs, ai=False))
    for step in (fetch_wikidata.main, fetch_news.main, profile, *((build_funding.main,) if ai else ())):
        try:
            step([slug])
        except Exception as e:  # noqa: BLE001  one missing section shouldn't stop the rest
            print(f"{step.__module__} failed for {slug}: {e}")
    if ats:
        note = f"Found its public job board on {ATS_NAMES[ats]} ({probe.get('open_jobs') or 0} open roles)."
    elif probe.get("ats"):
        note = f"Its jobs are on {probe['ats'].title()}, which we can't read yet, so no roles are listed."
    else:
        note = "We found no public job board, so no roles are listed. The brief comes from its own website."
    finish(db, rid, "added", slug, None, note + (" Roles are still loading." if ats else ""))

    # Then its jobs, and the requested role among them.
    if ats:
        fetch_jobs.main([slug])
        finish(db, rid, "added", slug, find_role(db, slug, title), note)


def main(limit: int = 10) -> int:
    with psycopg.connect(os.environ["SUPABASE_DB_URL"]) as db:
        pending = db.execute("""select id, company_name, website, role_title from company_requests
                                where status = 'pending' order by created_at limit %s""", (limit,)).fetchall()
        print(f"{len(pending)} pending requests")
        for req in pending:
            try:
                process(db, req)
            except Exception as e:  # noqa: BLE001
                db.rollback()
                finish(db, req[0], "failed", note=f"Processing failed: {str(e)[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 10))
