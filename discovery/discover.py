"""Step 1: gather candidate startups from the discovery sources.

Merges duplicates across sources (same website), drops companies the list
already covers (same website or same name in data/startups_india.csv or
data/companies.csv) and writes discovery/candidates.csv for the probe.

Usage: python discovery/discover.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import sources  # noqa: E402
from intel.requests import norm_name, usable_website  # noqa: E402

BSM_KEYS = ("bsm_roles", "bsm_engineering_roles", "bsm_hiring")
FIELDS = ["name", "website", "city", "sector", "source", "source_url", "yc_jobs",
          *BSM_KEYS, "funding_news"]


def known(root: Path = ROOT) -> tuple[set[str], set[str]]:
    """Websites and names the list already covers, not counting earlier discoveries.

    Earlier discovery rows are rediscovered so their facts stay current. to_site.py
    also copies them into data/companies.csv (without a source), so a companies.csv
    row with the website of a discovery row counts as a discovery too."""
    sites, names, found = set(), set(), set()
    for r in csv.DictReader(open(root / "data/startups_india.csv", encoding="utf-8")):
        site = usable_website(r.get("website", ""))
        if r.get("source", "") and r["source"] not in sources.EXISTING_SOURCES:
            found.add(site)
            continue
        sites.add(site)
        names.add(norm_name(r.get("name", "")))
    for r in csv.DictReader(open(root / "data/companies.csv", encoding="utf-8")):
        site = usable_website(r.get("website", ""))
        if site in found and site not in sites:
            continue
        sites.add(site)
        names.add(norm_name(r.get("name", "")))
    sites.discard("")
    names.discard("")
    return sites, names


def merge(rows: list[dict], sites: set[str], names: set[str]) -> list[dict]:
    """One row per website, sources joined with '; '. First non-empty name/city/sector wins
    (sources are collected in order of how reliable their names are)."""
    out: dict[str, dict] = {}
    for r in rows:
        site = r["website"]
        if site in sites or (r["name"] and norm_name(r["name"]) in names):
            continue
        cur = out.get(site)
        if not cur:
            out[site] = dict(r)
            continue
        for k in ("name", "city", "sector", "yc_jobs"):
            cur[k] = cur.get(k) or r.get(k, "")
        for k in (*BSM_KEYS, "funding_news"):
            if r.get(k) and not cur.get(k):
                cur[k] = r[k]
        if r["source"] not in cur["source"].split("; "):
            cur["source"] += "; " + r["source"]
            cur["source_url"] += " " + r["source_url"]
    # A name seen under two websites is ambiguous: keep the first (more reliable source).
    seen, final = set(), []
    for r in out.values():
        n = norm_name(r["name"]) if r["name"] else ""
        if n and n in seen:
            continue
        seen.add(n)
        final.append(r)
    return final


def main() -> int:
    rows = sources.collect()
    sites, names = known()
    cands = merge(rows, sites, names)
    with open(HERE / "candidates.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in FIELDS} for r in cands)
    print(f"{len(rows)} found, {len(cands)} new after dropping duplicates and companies already listed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
