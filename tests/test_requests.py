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


from intel.requests import clean_name, yc_fit, yc_match  # noqa: E402

YC = [
    {"name": "Weekday", "website": "https://weekday.works", "batch": "Winter 2021", "status": "Active",
     "regions": ["India", "Remote"], "all_locations": "Bengaluru, KA, India; Remote", "url": "https://www.ycombinator.com/companies/weekday"},
    {"name": "Weekday", "website": "https://weekday.example", "batch": "Summer 2012", "status": "Inactive", "regions": [], "all_locations": ""},
    {"name": "Acme", "website": "https://acme.com", "batch": "Winter 2019", "status": "Acquired", "regions": ["India"], "all_locations": "Pune"},
]


def test_clean_name_drops_yc_tag_and_asides():
    assert clean_name("Weekday AI (YC W21)") == ("Weekday AI", "Winter 2021")
    assert clean_name("Acme (Series B) | Careers") == ("Acme", None)
    assert clean_name("Razorpay") == ("Razorpay", None)


def test_yc_match_by_name_and_batch():
    assert yc_match(YC, "Weekday AI", "Winter 2021", "")["website"] == "https://weekday.works"
    assert yc_match(YC, "Weekday AI", None, "") is None           # two Weekdays, no batch: don't guess
    assert yc_match(YC, "Anything", None, "acme.com")["name"] == "Acme"


def test_yc_fit():
    assert yc_fit(YC[0]) == (True, "")
    assert yc_fit(YC[1])[0] is False
    assert yc_fit(YC[2])[0] is False
