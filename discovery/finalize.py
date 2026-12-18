"""Step 3: add the probed discoveries to data/startups_india.csv.

Rows that came from expansion/finalize.py are kept as they are; earlier
discovery rows are replaced by this run's. A candidate is turned away (and
written to discovery/rejected.csv with the reason) when:
  * its website did not answer, except a Y Combinator company whose site only
    blocks automated checks (kept as uncertain: YC's directory is the source),
  * the homepage now redirects to another company's domain (often acquired or renamed),
  * the domain is parked or for sale,
  * manual review says so (DROP below).

Usage: python discovery/finalize.py
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import sources  # noqa: E402

OUT = ROOT / "data/startups_india.csv"
FIELDS = ["name", "website", "city", "sector", "careers_url", "ats", "slug", "board_url",
          "api_confirmed", "open_jobs", "bengaluru_jobs", "schema_jobposting", "confidence",
          "source", "source_url", "notes"]

# Manual review: website -> reason (public reporting).
DROP: dict[str, str] = {
    "zipdial.io": "acquired by Twitter in 2015",
    "recko.io": "acquired by Stripe in 2021",
    "perpule.com": "acquired by Amazon in 2021",
}

# Names the source page spells oddly (website -> name the company uses).
RENAME = {
    "digiicampus.com": "Digii",
    "glip.gg": "Glip",
    "urbanpiper.com": "UrbanPiper",
    "trillbit.com": "Trillbit",
    "llumo.ai": "LLUMO AI",
    "biggiesburger.com": "Biggies Burger",
}
LEGAL = re.compile(r"[\s,]+(pvt\.?|private)\s*(ltd\.?|limited)\.?$|[\s,]+(inc|llp|ltd)\.?$", re.I)


def tidy_name(name: str, site: str, site_name: str) -> str:
    if site in RENAME:
        return RENAME[site]
    def domainish(n: str) -> bool:
        return n.lower().removeprefix("www.") == site or "_" in n

    if name and (name.islower() or domainish(name)) and site_name and not domainish(site_name):
        name = site_name     # 'zypp' on the portfolio page, 'Zypp Electric' on the homepage
    elif domainish(name):
        stem = site.split(".")[0] if name.lower().removeprefix("www.") == site else name
        name = stem.replace("_", " ").title()   # 'www.farmdidi.com' -> 'Farmdidi'
    return LEGAL.sub("", name).strip()


def decide(r: dict) -> tuple[dict | None, str]:
    """(row for startups_india.csv, '') or (None, why it was turned away)."""
    site = r["website"]
    if site in DROP:
        return None, DROP[site]
    if r.get("parked"):
        return None, "domain is parked or for sale"
    if r.get("redirect_to"):
        return None, f"site now redirects to {r['redirect_to']} (acquired or renamed?)"
    notes = r.get("notes", "")
    if not r.get("reachable"):
        code = notes.split("HTTP ")[-1].rstrip(")") if "HTTP" in notes else ""
        if r["source"].startswith("Y Combinator") and code in ("403", "429", "405"):
            notes = "site blocks automated checks; website from Y Combinator's directory, not verified"
        else:
            return None, f"website did not answer the probe (HTTP {code or 'none'})"
    name = tidy_name(r["name"] or r.get("site_name") or "", site, r.get("site_name") or "")
    if not name:
        name = site.split(".")[0].capitalize()
        notes = "; ".join(x for x in (notes, "name taken from the domain; check it") if x)
    elif not r["name"]:
        notes = "; ".join(x for x in (notes, "name from the company's homepage") if x)
    city = r.get("city") or ""
    if not city and r.get("home_city"):
        city = r["home_city"]
        notes = "; ".join(x for x in (notes, "city from the company's homepage") if x)
    if notes.startswith("slug guess;"):
        notes += "; check the board is this company's"
    if not r.get("ats") and r.get("yc_jobs"):
        r = {**r, "ats": "ycombinator", "board_url": r["yc_jobs"], "careers_url": r.get("careers_url") or r["yc_jobs"]}
        notes = "; ".join(x for x in (notes.replace("site reachable; no careers page or job board found", "").strip("; "),
                                       "hiring on Y Combinator's job board") if x)
    if r.get("bsm_hiring"):
        notes = "; ".join(x for x in (notes, f"Bangalore Startup Map lists {r['bsm_hiring']}") if x)
    if r.get("funding_news"):
        guessed = all(s.startswith("Funding news") for s in (r.get("source") or "").split("; "))
        notes = "; ".join(x for x in (notes, r["funding_news"],
                                       guessed and "website guessed from the name and checked on its homepage") if x)
    row = {**r, "name": name, "city": city, "notes": notes,
           "careers_url": re.sub(r":443(?=/|$)", "", r.get("careers_url") or "")}
    return {k: row.get(k, "") for k in FIELDS}, ""


def main() -> int:
    kept = [r for r in csv.DictReader(open(OUT, encoding="utf-8")) if r["source"] in sources.EXISTING_SOURCES]
    added, rejected = [], []
    for r in csv.DictReader(open(HERE / "results.csv", encoding="utf-8")):
        row, why = decide(r)
        if row:
            added.append(row)
        else:
            rejected.append({"name": r["name"] or r.get("site_name", ""), "website": r["website"],
                             "source": r["source"], "reason": why})
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in FIELDS} for r in kept + added)
    with open(HERE / "rejected.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["name", "website", "source", "reason"])
        w.writeheader()
        w.writerows(rejected)
    print(f"{len(kept)} existing + {len(added)} discovered -> {OUT.name}; {len(rejected)} turned away")
    return 0


if __name__ == "__main__":
    sys.exit(main())
