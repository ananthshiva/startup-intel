import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.contributions import job_analysis, profile_claims, unquoted_words, valid_model  # noqa: E402

PAGES = [("https://acme.in/", "Acme builds payroll software for small businesses in India.\n"
                              "Trusted by Zomato and Swiggy.\nFounded in 2019 by Priya Rao and Arjun Mehta.")]


def test_value_must_restate_the_quote():
    q = "Acme builds payroll software for small businesses in India."
    assert unquoted_words("Payroll software for small businesses", q) == []
    assert unquoted_words("Builds payroll software", q, subject="Acme") == []
    assert unquoted_words("A scam selling payroll software", q) == ["scam", "selling"]
    assert unquoted_words("Does not build payroll software", q) == ["does", "not"]


def test_profile_keeps_only_quoted_restatements():
    result = {
        "what_it_sells": [
            {"value": "Payroll software for small businesses", "page": 0,
             "quote": "Acme builds payroll software for small businesses in India."},
            {"value": "Fraudulent payroll software", "page": 0,           # spin on a real quote
             "quote": "Acme builds payroll software for small businesses in India."},
        ],
        "named_customers": [{"value": "Zomato", "page": 0, "quote": "Trusted by Zomato and Swiggy."},
                            {"value": "Flipkart", "page": 0, "quote": "Trusted by Flipkart."}],   # quote not on page
        "founders": [{"value": "Priya Rao", "page": 0, "quote": "Founded in 2019 by Priya Rao and Arjun Mehta."}],
        "investors": "not a list",
    }
    kept, rejected = profile_claims("acme", "Acme", PAGES, result, "gemini-2.5-flash")
    facts = {(c.field, c.value) for c in kept if c.label != "unavailable"}
    assert facts == {("what_it_sells", "Payroll software for small businesses"),
                     ("named_customers", "Zomato"), ("founders", "Priya Rao")}
    assert len(rejected) == 2
    assert all(c.extraction_method == "llm:gemini-2.5-flash:visitor-key" for c in kept)
    unavailable = {c.field for c in kept if c.label == "unavailable"}
    assert "investors" in unavailable and "what_it_sells" not in unavailable


def test_profile_rejects_garbage():
    kept, rejected = profile_claims("acme", "Acme", PAGES, ["nope"], "gemini-2.5-flash")
    assert kept == [] and rejected


DESC = "We need 3+ years of experience with SQL.\nYou will build dashboards for the sales team."


def test_job_analysis_text_must_use_posting_words():
    result = {"skills": [{"name": "SQL", "importance": "required", "category": "technical",
                          "quote": "3+ years of experience with SQL"}],
              "experience": [{"text": "10 years leading teams", "quote": "3+ years of experience with SQL"}],
              "responsibilities": [{"text": "Build dashboards", "quote": "You will build dashboards for the sales team."},
                                   {"text": "Babysit the CEO", "quote": "You will build dashboards for the sales team."}]}
    clean, rejected = job_analysis(result, DESC)
    assert [s["name"] for s in clean["skills"]] == ["SQL"]
    assert clean["experience"] is None
    assert [r["text"] for r in clean["responsibilities"]] == ["Build dashboards"]
    assert rejected == 2


def test_model_names():
    assert valid_model("gemini-2.5-flash-lite")
    assert valid_model("claude-opus-5-5") and valid_model("gpt-6.2-sol") and valid_model("gpt-5.4-mini")
    assert not valid_model("o3") and not valid_model("llama-4") and not valid_model("gemini-2.5'; drop table") and not valid_model(None)


def test_funding_rows_use_our_headlines_only():
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
    from intel.contributions import funding_rows
    from intel.funding import check_item
    news = [("Acme raises $5 million in Series A led by Accel", "https://n/1", "ET", None),
            ("Acme opens new office in Pune", "https://n/2", "Mint", None)]
    result = {"urls": ["https://n/2", "https://n/1", "https://evil/3"],
              "items": [{"headline": 1, "status": "raised", "round": "Series A", "amount": "$5 million", "investors": ["Accel"]},
                        {"headline": 0, "status": "raised", "round": "Unspecified", "amount": "", "investors": []},   # office news
                        {"headline": 2, "status": "raised", "round": "Seed", "amount": "", "investors": []}]}       # unknown URL
    lined, rows = funding_rows(result, news)
    assert [i["headline"] for i in lined["items"]] == [1]
    clean, _ = check_item(lined["items"][0], rows[1][0])
    assert clean["amount"] == "$5 million" and clean["investors"] == ["Accel"]
