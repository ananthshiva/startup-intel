import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.ats import html_to_text, parse  # noqa: E402

GREENHOUSE = {"jobs": [{
    "id": 101, "title": " Business Analyst ", "absolute_url": "https://boards.greenhouse.io/x/jobs/101",
    "location": {"name": "Bengaluru"}, "departments": [{"name": "Strategy"}],
    "content": "&lt;p&gt;Use &lt;strong&gt;SQL&lt;/strong&gt; &amp;amp; Excel&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Dashboards&lt;/li&gt;&lt;/ul&gt;",
}]}

LEVER = [{
    "id": "abc", "text": "Backend Engineer", "hostedUrl": "https://jobs.lever.co/x/abc",
    "applyUrl": "https://jobs.lever.co/x/abc/apply",
    "categories": {"location": "Bangalore", "team": "Engineering", "commitment": "Full-time"},
    "descriptionPlain": "Build payment APIs.",
    "lists": [{"text": "Requirements", "content": "<li>Go or Java</li><li>Postgres</li>"}],
    "salaryRange": {"min": 2000000, "max": 3000000, "currency": "INR", "interval": "per-year-salary"},
}]

ASHBY = {"jobs": [
    {"id": "j1", "title": "Product Manager", "location": "Bengaluru", "department": "Product",
     "employmentType": "FullTime", "descriptionPlain": "Own the roadmap.", "isListed": True,
     "jobUrl": "https://jobs.ashbyhq.com/x/j1", "applyUrl": "https://jobs.ashbyhq.com/x/j1/application",
     "compensation": {"compensationTierSummary": "₹30L – ₹45L"}},
    {"id": "j2", "title": "Hidden", "isListed": False, "jobUrl": "u"},
]}


def test_greenhouse():
    [j] = parse("greenhouse", "x", json.dumps(GREENHOUSE))
    assert j.title == "Business Analyst" and j.location == "Bengaluru" and j.department == "Strategy"
    assert "Use SQL & Excel" in j.description_text and "• Dashboards" in j.description_text
    assert j.apply_url == j.posting_url


def test_lever():
    [j] = parse("lever", "x", json.dumps(LEVER))
    assert j.apply_url.endswith("/apply") and j.employment_type == "Full-time"
    assert "Requirements" in j.description_text and "• Postgres" in j.description_text
    assert j.compensation.startswith("INR 2,000,000–3,000,000")


def test_ashby_skips_unlisted():
    jobs = parse("ashby", "x", json.dumps(ASHBY))
    assert [j.title for j in jobs] == ["Product Manager"]
    assert jobs[0].compensation == "₹30L – ₹45L"


def test_html_to_text_empty():
    assert html_to_text(None) is None and html_to_text("<p> </p>") is None
