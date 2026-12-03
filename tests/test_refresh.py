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


class _FakeDB:
    """Just enough of a psycopg connection for upsert_companies."""

    def __init__(self, existing):
        self.rows = dict(existing)  # slug -> (id, name, website)
        self.writes = []

    def execute(self, sql, params=None):
        db = self

        class R:
            def fetchall(self):
                return [(cid, slug, n, w) for slug, (cid, n, w) in db.rows.items()]

            def fetchone(self):
                slug, name, website = params
                cid = db.rows.get(slug, (len(db.rows) + 1,))[0]
                db.rows[slug] = (cid, name, website)
                db.writes.append(slug)
                return (cid,)

        return R()

    def transaction(self):
        import contextlib
        return contextlib.nullcontext()


def test_upsert_writes_only_new_or_changed_companies():
    from intel.refresh import upsert_companies
    db = _FakeDB({"a": (1, "A", "a.com"), "b": (2, "B", "b.com")})
    rows = [{"slug": "a", "name": "A", "website": "a.com"},
            {"slug": "b", "name": "B Labs", "website": "b.com"},
            {"slug": "c", "name": "C", "website": ""}]
    ids = upsert_companies(db, rows)
    assert db.writes == ["b", "c"]
    assert ids == {"a": 1, "b": 2, "c": 3}
