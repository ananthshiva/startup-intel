import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "fetchers"))
from intel.claims import ClaimRejected  # noqa: E402
from intel.linkedin import check_page  # noqa: E402

URL = "https://www.linkedin.com/company/acmepay/"
ACME = {"slug": "acmepay", "name": "Acmepay", "website": "acmepay.com"}
NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)


def fact(label, value, shown=None):
    return {"value": value, "quote": f"{label}: {shown or value}"}


FACTS = {
    "website": fact("Website", "https://www.acmepay.com"),
    "founded": fact("Founded", "2014"),
    "team_size": fact("Company size", "1,001-5,000 employees"),
    "headquarters": fact("Headquarters", "Bengaluru, Karnataka"),
    "industry": fact("Industry", "Financial Services"),
    "specialties": fact("Specialties", "Payments, Payment Gateway, and Payroll"),
}


def test_all_details_kept_as_reported_claims_citing_the_page():
    claims = check_page(ACME, URL, "Acmepay", FACTS, NOW)
    got = {c.field: c.value for c in claims}
    assert got == {"li_website": "https://www.acmepay.com", "li_founded": "2014", "li_team_size": "1,001-5,000 employees",
                   "li_headquarters": "Bengaluru, Karnataka", "li_industry": "Financial Services",
                   "li_specialties": "Payments, Payment Gateway, and Payroll"}
    for c in claims:
        assert (c.label, c.source_url, c.source_name, c.extraction_method) == ("reported", URL, "LinkedIn company page", "extension:linkedin")
        assert c.value in c.quote
    size = next(c for c in claims if c.field == "li_team_size")
    assert (size.stale_after - NOW).days == 183


def test_page_for_another_company_is_rejected():
    other = dict(FACTS, website=fact("Website", "https://acmepay-clone.io"))
    with pytest.raises(ClaimRejected, match="acmepay-clone.io"):
        check_page(ACME, URL, "Acmepay", other, NOW)


def test_without_a_website_the_names_must_match():
    no_site = {k: v for k, v in FACTS.items() if k != "website"}
    assert check_page(ACME, URL, "Acmepay Pvt Ltd", no_site, NOW)
    with pytest.raises(ClaimRejected, match="doesn't name Acmepay"):
        check_page(ACME, URL, "Acme Payments Bank", no_site, NOW)
    # A company we hold no website for is matched by name too.
    assert check_page({**ACME, "website": ""}, URL, "Acmepay", FACTS, NOW)


def test_only_linkedin_company_links():
    for bad in ("https://www.linkedin.com/in/someone/", "https://evil.io/company/acmepay/", "http://www.linkedin.com/company/acmepay/"):
        with pytest.raises(ClaimRejected, match="LinkedIn company page"):
            check_page(ACME, bad, "Acmepay", FACTS, NOW)


def test_values_outside_their_quote_or_shape_are_dropped():
    facts = {
        "website": FACTS["website"],
        "founded": fact("Founded", "2031"),                       # in the future
        "team_size": fact("Company size", "Self-employed"),       # not a size
        "headquarters": {"value": "Mumbai", "quote": "Headquarters: Bengaluru"},  # not in its quote
        "industry": fact("Industry", "x" * 200),                  # too long
        "valuation": fact("Valuation", "$1 billion"),             # not a field we take
    }
    claims = check_page(ACME, URL, "Acmepay", facts, NOW)
    assert [c.field for c in claims] == ["li_website"]
    with pytest.raises(ClaimRejected, match="none of the details"):
        check_page(ACME, URL, "Acmepay", {"website": FACTS["website"] | {"value": "acmepay.com/x y"}}, NOW)
