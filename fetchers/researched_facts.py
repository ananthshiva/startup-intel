"""Facts researched by hand from public sources, shown on the briefs without the database.

Usage: python fetchers/researched_facts.py [--check]

Reads data/researched_facts.csv (one fact per row: slug, field, value, source
name, URL, published and retrieved dates, and the words from the source as the
quote: a news headline, or a sentence from an article or the company's own page;
an undated page uses the day it was read as its published date), runs every row
through the same quote check as the fetchers (`intel.claims.check_claim`: every
number and name in the value must be in the headline), and writes the rows that
pass to web/lib/researched-facts.json, which the brief page adds to the
company's claims as Reported. With --check it only reports rows that fail.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from intel.claims import Claim, ClaimRejected, check_claim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/researched_facts.csv"
OUT = ROOT / "web/lib/researched-facts.json"
COMPANIES = ROOT / "data/companies.csv"
# The fields a brief already shows: funding and stage, the At a glance list, and The business.
FIELDS = {
    "funding_round", "listed", "status",
    "founded", "founders", "investors", "team_size",
    "what_it_sells", "customers", "named_customers",
}


def load(path: Path = SRC) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def check_row(row: dict, names: dict[str, str]) -> None:
    """Raise ClaimRejected unless the row is a well-formed, quote-checked Reported claim."""
    if row["slug"] not in names:
        raise ClaimRejected(f"unknown company {row['slug']!r}")
    if row["field"] not in FIELDS:
        raise ClaimRejected(f"unknown field {row['field']!r}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["published"] or ""):
        raise ClaimRejected("published must be a YYYY-MM-DD date")
    date.fromisoformat(row["published"])
    if not row["source_url"].startswith("https://"):
        raise ClaimRejected("source_url must be an https link")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row.get("retrieved") or ""):
        raise ClaimRejected("retrieved must be a YYYY-MM-DD date")
    # "In talks:" and "IPO:" are our own status prefixes (as in intel.funding.round_text), not headline words.
    value = re.sub(r"^(In talks|IPO):\s*", "", row["value"])
    check_claim(
        Claim(company=row["slug"], field=row["field"], value=value, label="reported",
              extraction_method="manual", source_url=row["source_url"], source_name=row["source_name"],
              quote=row["quote"], published_at=row["published"]),
        subject=names[row["slug"]],
    )


def company_names() -> dict[str, str]:
    with COMPANIES.open(newline="", encoding="utf-8") as f:
        return {r["slug"]: r["name"] for r in csv.DictReader(f)}


def main(check_only: bool = False) -> int:
    names = company_names()
    rows, failed = load(), 0
    out: dict[str, list[dict]] = {}
    for i, row in enumerate(rows, start=2):
        try:
            check_row(row, names)
        except (ClaimRejected, ValueError) as e:
            failed += 1
            print(f"line {i} ({row.get('slug')}): {e}", file=sys.stderr)
            continue
        out.setdefault(row["slug"], []).append(
            {k: row[k] for k in ("field", "value", "source_name", "source_url", "published", "retrieved", "quote")})
    if not check_only:
        OUT.write_text(json.dumps({"source": SRC.relative_to(ROOT).as_posix(), "companies": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {sum(map(len, out.values()))} facts for {len(out)} companies to {OUT.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
