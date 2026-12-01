import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.jobmatch import check_analysis  # noqa: E402

DESC = """We are hiring a Business Analyst in Bengaluru.
Requirements:
• 2+ years of experience in business analysis
• Strong SQL and Excel skills
• Experience with Power BI or Tableau is a plus
• Stakeholder management
You will build dashboards and analyse operational data."""


def test_keeps_quoted_skills_and_drops_invented():
    raw = {
        "skills": [
            {"name": "SQL", "importance": "required", "category": "technical", "quote": "Strong SQL and Excel skills"},
            {"name": "Excel", "importance": "required", "category": "tool", "quote": "Strong SQL and Excel skills"},
            {"name": "Power BI", "importance": "preferred", "category": "tool", "quote": "Experience with Power BI or Tableau is a plus"},
            {"name": "Python", "importance": "required", "category": "technical", "quote": "Strong SQL and Excel skills"},   # not in quote
            {"name": "Stakeholder management", "importance": "required", "category": "communication", "quote": "Stakeholder management"},
            {"name": "Leadership", "importance": "required", "category": "leadership", "quote": "Lead a team of 5"},       # quote not in posting
            {"name": "sql", "importance": "required", "category": "technical", "quote": "Strong SQL and Excel skills"},     # duplicate
        ],
        "experience": [{"text": "2+ years in business analysis", "quote": "2+ years of experience in business analysis"}],
        "responsibilities": [{"text": "Build dashboards", "quote": "You will build dashboards"},
                             {"text": "Manage budgets", "quote": "manage the budget"}],
    }
    clean, rejected = check_analysis(raw, DESC)
    assert [s["name"] for s in clean["skills"]] == ["SQL", "Excel", "Power BI", "Stakeholder management"]
    assert clean["skills"][2]["importance"] == "preferred"
    assert clean["experience"]["text"].startswith("2+ years")
    assert [r["text"] for r in clean["responsibilities"]] == ["Build dashboards"]
    assert rejected == 3


def test_experience_number_must_be_in_quote():
    raw = {"skills": [], "experience": [{"text": "5 years", "quote": "2+ years of experience in business analysis"}],
           "responsibilities": []}
    clean, rejected = check_analysis(raw, DESC)
    assert clean["experience"] is None and rejected == 1
