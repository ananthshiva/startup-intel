"""Put every startup in data/startups_india.csv on the site, each with a brief.

The site tracks the companies in data/companies.csv: the fetchers build a brief
for each one (business, news, funding, founders) whether or not we can read its
jobs. A row gets a job board (ats, board), synced daily by fetch_jobs.py, only
when it is a Greenhouse, Lever or Ashby board that is
  * linked from the company's own site or careers page, or
  * a slug guess that data/board_checks.csv confirms (its postings name the
    company's domain), or marks likely and manual review below accepts.
Every other startup is added with an empty board: brief only, no synced jobs.

Existing rows in data/companies.csv are never changed. DISCOVER_COUNT (if set)
caps how many new companies one run adds: the rest wait in
data/startups_india.csv and are added by later runs, so new companies reach the
intel service's queue (fetchers/gather.py) about as fast as it can cover them.

It also writes web/lib/directory.json: every startup in the list with its brief's
slug, city, sector, careers page, job board and where we found it, for the
site's /startups page (browse by city and sector).

Usage: python discovery/to_site.py
"""

from __future__ import annotations

import csv
import json
import os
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


def news_query(name: str) -> str:
    """A one-word name ('Swift', 'Reo', 'Bolt') is also a car, a word or a
    person, so its Google News search also needs a startup word somewhere in
    the article. Longer names are searched as an exact phrase (the default)."""
    return f'"{name}" (startup OR founder OR funding OR raises)' if len(name.split()) == 1 else ""


def new_rows(listed: list[dict], site_rows: list[dict], checks: dict[str, str]) -> list[dict]:
    taken = {c["slug"] for c in site_rows}
    sites = {usable_website(c["website"]) for c in site_rows}
    names = {norm_name(c["name"]) for c in site_rows}
    boards = {(c["ats"], c["board"].lower()) for c in site_rows}
    out = []
    for r in listed:
        site = usable_website(r["website"])
        if not site or site in sites or norm_name(r["name"]) in names:
            continue
        synced = board_ok(r, checks) and (r["ats"], r["slug"].lower()) not in boards
        slug = slugify(r["name"], taken)
        taken.add(slug)
        sites.add(site)
        names.add(norm_name(r["name"]))
        if synced:
            boards.add((r["ats"], r["slug"].lower()))
        out.append({"slug": slug, "name": r["name"], "website": r["website"], "ats": r["ats"] if synced else "",
                    "board": r["slug"] if synced else "", "news_query": news_query(r["name"])})
    return out


ATS_LABEL = {"greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby", "keka": "Keka",
             "darwinbox": "Darwinbox", "zohorecruit": "Zoho Recruit", "freshteam": "Freshteam",
             "workable": "Workable", "turbohire": "TurboHire", "workday": "Workday", "instahyre": "Instahyre",
             "notion": "Notion", "ycombinator": "Y Combinator", "smartrecruiters": "SmartRecruiters"}


def directory(listed: list[dict], site_rows: list[dict], checks: dict[str, str]) -> list[dict]:
    """Every startup in the list, with the slug of its brief, for the /startups page.
    A guessed board that wasn't confirmed as the company's own is left out."""
    slug_of = {usable_website(c["website"]): c["slug"] for c in site_rows}
    synced = {usable_website(c["website"]) for c in site_rows if c.get("ats")}
    out = []
    for r in listed:
        site = usable_website(r["website"])
        if site not in slug_of:
            continue
        if "slug guess" in r["notes"] and r["ats"] in FETCHABLE and not board_ok(r, checks):
            r = {**r, "ats": "", "board_url": "",
                 "careers_url": "" if r["careers_url"] == r["board_url"] else r["careers_url"]}
        careers = r["careers_url"] or r["board_url"]
        out.append({"l": slug_of[site], "n": r["name"], "w": r["website"], "c": r["city"], "s": r["sector"],
                    "j": careers, "b": ATS_LABEL.get(r["ats"], ""),
                    "f": r["source"] if r["source"] not in ("seed list", "public knowledge; website checked by probe")
                    else "", "y": 1 if site in synced else 0})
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
    waiting = 0
    if os.environ.get("DISCOVER_COUNT"):
        cap = int(os.environ["DISCOVER_COUNT"])
        add, waiting = add[:cap], max(0, len(add) - cap)
    with open(path, "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=fields).writerows(add)
    rest = directory(listed, site_rows + add, checks)
    (ROOT / "web/lib/directory.json").write_text(json.dumps(rest, ensure_ascii=False, separators=(",", ":")),
                                                  encoding="utf-8")
    print(f"{len(rest)} startups -> web/lib/directory.json")
    print(f"added {len(add)} companies to data/companies.csv ({sum(1 for r in add if r['ats'])} with a synced job board)"
          + (f"; {waiting} more wait for later runs" if waiting else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
