import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.refresh import Budget, read_companies, visit_order  # noqa: E402


def test_never_checked_first_then_oldest():
    now = datetime(2026, 12, 2)
    ids = {"a": 1, "b": 2, "c": 3, "d": 4}
    last = {1: now - timedelta(days=1), 3: now - timedelta(days=9)}
    assert visit_order(ids, last, now) == ["b", "d", "c", "a"]
    assert visit_order(ids, last, now, timedelta(days=7)) == ["b", "d", "c"]   # 'a' was checked yesterday


def test_budget():
    assert Budget(0).left() and Budget(5).left()
    b = Budget(1)
    b.end -= 120
    assert not b.left()


def test_every_tracked_startup_is_in_companies_csv():
    rows = read_companies()
    assert len(rows) > 1000
    assert len({r["slug"] for r in rows}) == len(rows)
    assert all(r["website"] for r in rows)
    assert all(not r["ats"] or r["board"] for r in rows)   # a board only where jobs are synced
