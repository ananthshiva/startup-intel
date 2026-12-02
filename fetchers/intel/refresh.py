"""Shared plumbing for fetchers that cover every tracked company.

* upsert_companies: every row of data/companies.csv gets a companies row, so it
  has a brief page whether or not we can read its jobs.
* due: companies in the order a task should visit them (never checked first,
  then least recently checked), skipping ones checked within `min_age`.
* mark: record that a task looked at a company, whatever it found.
* Budget: stop starting new companies once a run's time is up, so a scheduled
  job finishes cleanly and the next run carries on where this one stopped.
"""

from __future__ import annotations

import csv
import time
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_companies(only: list[str] | None = None) -> list[dict]:
    rows = list(csv.DictReader(open(ROOT / "data/companies.csv", encoding="utf-8")))
    return [r for r in rows if not only or r["slug"] in only]


def upsert_companies(db, rows: list[dict]) -> dict[str, int]:
    """slug -> company id, adding or renaming companies as needed."""
    ids = {}
    with db.transaction():
        for c in rows:
            ids[c["slug"]] = db.execute(
                """insert into companies (slug, name, website) values (%s, %s, %s)
                   on conflict (slug) do update set name = excluded.name, website = excluded.website
                   returning id""", (c["slug"], c["name"], c["website"])).fetchone()[0]
    return ids


def due(db, task: str, ids: dict[str, int], min_age: timedelta = timedelta(0)) -> list[str]:
    """Slugs in visiting order: never checked, then oldest check first."""
    if not ids:
        return []
    now = db.execute("select now()").fetchone()[0]
    db.commit()
    try:
        last = dict(db.execute("select company_id, checked_at from refresh_log where task = %s and company_id = any(%s)",
                               (task, list(ids.values()))).fetchall())
    except Exception as e:  # noqa: BLE001  (migration 0010 not applied yet)
        db.rollback()
        print(f"refresh_log unavailable, visiting in list order: {e}")
        last = {}
    return visit_order(ids, last, now, min_age)


def visit_order(ids: dict[str, int], last: dict, now, min_age: timedelta = timedelta(0)) -> list[str]:
    order = sorted(ids, key=lambda s: (ids[s] in last, last.get(ids[s]) or now, s))
    return [s for s in order if ids[s] not in last or now - last[ids[s]] >= min_age]


def mark(db, company_id: int, task: str, outcome: str) -> None:
    """Commit the company's work, then note the check. A missing refresh_log
    table (migration 0010 not applied yet) never loses the work itself."""
    db.commit()
    try:
        db.execute("""insert into refresh_log (company_id, task, checked_at, outcome) values (%s, %s, now(), %s)
                      on conflict (company_id, task) do update set checked_at = now(), outcome = excluded.outcome""",
                   (company_id, task, outcome[:300]))
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        print(f"  (could not record the check: {e})")


class Budget:
    """Wall-clock budget for one run. `minutes` <= 0 means no limit."""

    def __init__(self, minutes: float):
        self.end = time.monotonic() + minutes * 60 if minutes > 0 else None

    def left(self) -> bool:
        return self.end is None or time.monotonic() < self.end
