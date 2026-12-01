import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.requests import best_role, norm_name, slugify, usable_website  # noqa: E402


def test_names_match_without_legal_suffixes():
    assert norm_name("Zestmoney Technologies Pvt Ltd") == norm_name("ZestMoney")
    assert norm_name("Razorpay Software Private Limited") == "razorpay"


def test_job_sites_are_never_a_company_website():
    assert usable_website("https://www.linkedin.com/company/acme") == ""
    assert usable_website("in.linkedin.com") == ""
    assert usable_website("https://careers.acme.co.in/jobs/1") == "acme.co.in"


def test_slug_is_unique():
    assert slugify("Acme Technologies Pvt Ltd", set()) == "acme"
    assert slugify("Acme", {"acme"}) == "acme-2"


def test_role_match():
    jobs = [(1, "Senior Backend Engineer"), (2, "Product Designer")]
    assert best_role("Sr. Backend Engineer", jobs) == 1
    assert best_role("Data Analyst", jobs) is None


from intel.requests import fit_check  # noqa: E402

FACTS = {"qid": "Q1", "inception": None, "exchanges": [], "dissolved": None, "employees": None}


def test_unknown_companies_fit():
    assert fit_check(None, set(), 0, "acme.com", 2026) == (True, "")


def test_listed_old_big_or_dissolved_do_not_fit():
    assert not fit_check({**FACTS, "exchanges": ["NSE"]}, {"Q668"}, 0, "x.com", 2026)[0]
    assert not fit_check({**FACTS, "inception": "1995"}, {"Q668"}, 0, "x.com", 2026)[0]
    assert not fit_check({**FACTS, "employees": {"n": "25000"}}, {"Q668"}, 0, "x.com", 2026)[0]
    assert not fit_check({**FACTS, "dissolved": "2023"}, {"Q668"}, 0, "x.com", 2026)[0]
    ok, why = fit_check({**FACTS, "inception": "2015", "employees": {"n": "900"}}, {"Q668"}, 0, "x.com", 2026)
    assert ok and why == ""


def test_needs_an_india_link_only_when_records_say_elsewhere():
    assert not fit_check(FACTS, {"Q30"}, 0, "acme.com", 2026)[0]          # US company, no India roles
    assert fit_check(FACTS, {"Q30"}, 3, "acme.com", 2026)[0]              # but hiring in India
    assert fit_check(FACTS, {"Q30", "Q668"}, 0, "acme.com", 2026)[0]
