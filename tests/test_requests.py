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
