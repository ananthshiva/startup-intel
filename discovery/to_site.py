"""Put startups from data/startups_india.csv whose jobs the site can sync onto the site.

The site lists the companies in data/companies.csv: fetch_jobs.py syncs their
Greenhouse, Lever or Ashby boards daily and build_profiles.py writes their briefs.
This adds every startup in the list with such a board, when the board is
  * linked from the company's own site or careers page, or
  * a slug guess that data/board_checks.csv confirms (its postings name the
    company's domain), or marks likely and manual review below accepts.

Existing rows in data/companies.csv are never changed.

It also writes web/lib/directory.json: every other startup in the list (name,
website, city, sector, careers page, job board and where we found it), shown
on the site's /startups page with a link to the company's own careers page.

Usage: python discovery/to_site.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fetchers"))
from intel.requests import norm_name, slugify, usable_website  # noqa: E402

FETCHABLE = {"greenhouse", "lever", "ashby"}
# Slug guesses whose postings only share a plain word with the company ('adaptive', 'butter'):
# checked by hand against the board, and not this company's.
NOT_THEIRS = {"adaptive.live", "armory.in", "empirical.run", "butter.money"}


def board_ok(r: dict, checks: dict[str, str]) -> bool:
    if r["ats"] not in FETCHABLE or not r["slug"] or r["api_confirmed"] != "yes":
        return False
    if "slug guess" not in r["notes"]:
        return True
    verdict = checks.get(r["website"], "")
    return verdict == "confirmed" or (verdict == "likely" and r["website"] not in NOT_THEIRS)


def new_rows(listed: list[dict], site_rows: list[dict], checks: dict[str, str]) -> list[dict]:
    taken = {c["slug"] for c in site_rows}
    sites = {usable_website(c["website"]) for c in site_rows}
    names = {norm_name(c["name"]) for c in site_rows}
    boards = {(c["ats"], c["board"].lower()) for c in site_rows}
    out = []
    for r in listed:
        if not board_ok(r, checks):
            continue
        if (usable_website(r["website"]) in sites or norm_name(r["name"]) in names
                or (r["ats"], r["slug"].lower()) in boards):
            continue
        slug = slugify(r["name"], taken)
        taken.add(slug)
        sites.add(usable_website(r["website"]))
        boards.add((r["ats"], r["slug"].lower()))
        out.append({"slug": slug, "name": r["name"], "website": r["website"], "ats": r["ats"],
                    "board": r["slug"], "news_query": ""})
    return out


ATS_LABEL = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "keka": "Keka",
             "darwinbox": "Darwinbox", "zohorecruit": "Zoho Recruit", "freshteam": "Freshteam",
             "workable": "Workable", "turbohire": "TurboHire", "workday": "Workday", "instahyre": "Instahyre",
             "notion": "Notion", "ycombinator": "Y Combinator", "smartrecruiters": "SmartRecruiters"}


def directory(listed: list[dict], site_rows: list[dict], checks: dict[str, str]) -> list[dict]:
    """Startups in the list that the site doesn't cover yet, for the /startups page.
    A guessed board that wasn't confirmed as the company's own is left out."""
    on_site = {usable_website(c["website"]) for c in site_rows}
    out = []
    for r in listed:
        if usable_website(r["website"]) in on_site:
            continue
        if "slug guess" in r["notes"] and r["ats"] in FETCHABLE and not board_ok(r, checks):
            r = {**r, "ats": "", "board_url": "",
                 "careers_url": "" if r["careers_url"] == r["board_url"] else r["careers_url"]}
        careers = r["careers_url"] or r["board_url"]
        out.append({"n": r["name"], "w": r["website"], "c": r["city"], "s": r["sector"],
                    "j": careers, "b": ATS_LABEL.get(r["ats"], ""),
                    "f": r["source"] if r["source"] not in ("seed list", "public knowledge; website checked by probe")
                    else ""})
    return sorted(out, key=lambda x: x["n"].lower())


def main() -> int:
    path = ROOT / "data/companies.csv"
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields, site_rows = list(reader.fieldnames or []), list(reader)
    listed = list(csv.DictReader(open(ROOT / "data/startups_india.csv", encoding="utf-8")))
    checks_file = ROOT / "data/board_checks.csv"
    checks = ({r["website"]: r["verdict"] for r in csv.DictReader(open(checks_file, encoding="utf-8"))}
              if checks_file.exists() else {})
    add = new_rows(listed, site_rows, checks)
    with open(path, "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=fields).writerows(add)
    rest = directory(listed, site_rows + add, checks)
    (ROOT / "web/lib/directory.json").write_text(json.dumps(rest, ensure_ascii=False, separators=(",", ":")),
                                                  encoding="utf-8")
    print(f"{len(rest)} more startups -> web/lib/directory.json")
    print(f"added {len(add)} companies to data/companies.csv: {', '.join(r['name'] for r in add)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
