"""Check job boards that were found by guessing their slug.

The probe sometimes finds a Greenhouse, Lever or Ashby board by trying the
company's name as the slug. A common name ('Juno', 'Apollo', 'Swift') can
belong to another company, so a guessed board is only trusted when its own
postings mention the company's website (e.g. 'cruxlabs.xyz' or 'cruxlabs').

Reads data/startups_india.csv, writes data/board_checks.csv:
  website, ats, slug, verdict (confirmed | likely | rejected | unreachable), evidence

Usage: python discovery/verify_boards.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UA = "startup-intel/0.1 (open-source research project)"
API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
}


def fetch_text(ats: str, slug: str) -> str | None:
    req = urllib.request.Request(API[ats].format(slug), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.dumps(json.load(r)).lower()
    except Exception:  # noqa: BLE001
        return None


def evidence(text: str, website: str) -> str:
    """The first sign in the postings that they are this company's: its domain, or the domain's stem."""
    site = website.lower()
    stem = site.split(".")[0]
    if site in text:
        return site
    if len(stem) >= 5 and re.search(rf"\b{re.escape(stem)}\b", text):
        return stem
    return ""


def main() -> int:
    rows = [r for r in csv.DictReader(open(ROOT / "data/startups_india.csv", encoding="utf-8"))
            if r["ats"] in API and "slug guess" in r["notes"]]
    out = []
    for r in rows:
        text = fetch_text(r["ats"], r["slug"])
        if text is None:
            verdict, ev = "unreachable", ""
        else:
            ev = evidence(text, r["website"])
            # The full domain is proof; the stem alone ('clueso') is only likely, as it may be a plain word.
            verdict = "confirmed" if ev == r["website"].lower() else "likely" if ev else "rejected"
        out.append({"website": r["website"], "ats": r["ats"], "slug": r["slug"], "verdict": verdict, "evidence": ev})
        print(f"{r['name']:24} {r['ats']:10} {r['slug']:20} {verdict} {ev}", flush=True)
    with open(ROOT / "data/board_checks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["website", "ats", "slug", "verdict", "evidence"])
        w.writeheader()
        w.writerows(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
