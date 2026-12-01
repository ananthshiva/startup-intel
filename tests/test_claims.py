import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.claims import Claim, ClaimRejected, check_claim  # noqa: E402

SOURCE = (
    "Bengaluru-based Nexora Technologies has raised $8 million in a Series A round "
    "led by Accel, with participation from Blume Ventures. The company was founded "
    "in 2019 by Priya Rao and Arjun Mehta."
)


def reported(value, quote):
    return Claim(company="nexora", field="funding_round", value=value, label="reported",
                 extraction_method="llm:test", source_url="https://example.com/a",
                 source_name="Example News", quote=quote)


def test_accepts_value_found_in_quote():
    c = reported("$8 million Series A led by Accel",
                 "has raised $8 million in a Series A round led by Accel")
    assert check_claim(c, SOURCE) is c


def test_rejects_invented_number():
    c = reported("$12 million Series A", "has raised $8 million in a Series A round")
    with pytest.raises(ClaimRejected, match="12"):
        check_claim(c, SOURCE)


def test_rejects_number_that_is_only_a_substring():
    c = reported("$80 million", "has raised $8 million")
    with pytest.raises(ClaimRejected, match="80"):
        check_claim(c)


def test_rejects_invented_investor_name():
    c = reported("Led by Sequoia", "led by Accel, with participation from Blume Ventures")
    with pytest.raises(ClaimRejected, match="Sequoia"):
        check_claim(c, SOURCE)


def test_rejects_quote_not_in_source():
    c = reported("$8 million", "raised $8 million last week from SoftBank")
    with pytest.raises(ClaimRejected, match="does not appear"):
        check_claim(c, SOURCE)


def test_indian_number_format_matches():
    c = reported("Paid-up capital ₹120000", "paid-up capital of ₹1,20,000")
    assert check_claim(c)


def test_founder_names_checked():
    ok = reported("Priya Rao", "founded in 2019 by Priya Rao and Arjun Mehta")
    assert check_claim(ok, SOURCE)
    bad = reported("Priya Rao and Karan Shah", "founded in 2019 by Priya Rao and Arjun Mehta")
    with pytest.raises(ClaimRejected, match="Karan Shah"):
        check_claim(bad, SOURCE)


def test_sourced_claim_needs_quote():
    c = reported("$8 million", None)
    with pytest.raises(ClaimRejected, match="need a source"):
        check_claim(c)


def test_unavailable_must_be_empty():
    assert check_claim(Claim("nexora", "revenue", None, "unavailable", "search"))
    with pytest.raises(ClaimRejected):
        check_claim(Claim("nexora", "revenue", "₹40 crore", "unavailable", "search"))


def test_estimate_needs_method():
    with pytest.raises(ClaimRejected, match="how it was made"):
        check_claim(Claim("nexora", "headcount", "120 to 180", "estimate", "calc:headcount"))
    assert check_claim(Claim("nexora", "headcount", "120 to 180", "estimate", "calc:headcount",
                             method_note="From 14 open roles and MCA filings"))


def test_freshness():
    job = Claim("nexora", "open_job", "Business Analyst", "verified", "ats_api")
    assert (job.stale_after - job.retrieved_at).days == 7


def test_plural_and_trailing_punctuation_of_names():
    c = reported("Stocks, ETFs and IPOs.", "invest in stocks, ETF and IPO offerings")
    assert check_claim(c)


def test_subject_name_allowed_without_quote():
    c = reported("Nexora sells billing software", "builds billing software for small businesses")
    with pytest.raises(ClaimRejected):
        check_claim(c)
    assert check_claim(c, subject="Nexora")
    other = reported("Nexora and Zoho sell billing software", "billing software")
    with pytest.raises(ClaimRejected, match="Zoho"):
        check_claim(other, subject="Nexora")
