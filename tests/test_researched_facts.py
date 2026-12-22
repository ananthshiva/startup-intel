import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fetchers"))
import researched_facts as rf  # noqa: E402
from intel.claims import ClaimRejected  # noqa: E402

NAMES = {"acme": "Acme"}


def row(**k):
    return {"slug": "acme", "field": "funding_round", "value": "Series A $10 Mn · Peak XV", "source_name": "Inc42",
            "source_url": "https://inc42.com/x", "published": "2026-01-02", "retrieved": "2026-12-17",
            "quote": "Acme Raises $10 Mn In Series A Led By Peak XV", **k}


def test_a_headline_that_states_the_value_passes():
    rf.check_row(row(), NAMES)
    rf.check_row(row(value="In talks: $10 Mn"), NAMES)


def test_company_facts_from_a_sentence_pass_when_the_sentence_states_them():
    q = "Founded in 2013 by Jane Roe, Acme sells payroll software."
    rf.check_row(row(field="founders", value="Jane Roe", quote=q), NAMES)
    rf.check_row(row(field="founded", value="2013", quote=q), NAMES)
    with pytest.raises(ClaimRejected):
        rf.check_row(row(field="founders", value="John Doe", quote=q), NAMES)
    with pytest.raises(ClaimRejected):
        rf.check_row(row(field="founded", value="2014", quote=q), NAMES)


@pytest.mark.parametrize("bad", [
    {"value": "Series A $12 Mn"},              # amount not in the headline
    {"value": "Series A $10 Mn · Accel"},      # investor not in the headline
    {"value": "Series B $10 Mn"},              # round not in the headline
    {"slug": "nobody"},
    {"field": "valuation"},
    {"published": "Jan 2026"},
    {"source_url": "http://inc42.com/x"},
])
def test_rows_the_headline_does_not_support_are_rejected(bad):
    with pytest.raises((ClaimRejected, ValueError)):
        rf.check_row(row(**bad), NAMES)


def test_every_researched_fact_passes_and_the_site_file_is_current():
    names = rf.company_names()
    rows = rf.load()
    for r in rows:
        rf.check_row(r, names)
    site = json.loads(rf.OUT.read_text(encoding="utf-8"))["companies"]
    assert sum(map(len, site.values())) == len(rows), "run python fetchers/researched_facts.py"
