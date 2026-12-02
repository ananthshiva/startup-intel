import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "discovery"))
import discover  # noqa: E402
import finalize  # noqa: E402
import sources  # noqa: E402
from probe import site_name  # noqa: E402


def test_yc_keeps_active_indian_companies_only():
    yc = [
        {"name": "Acme", "website": "https://acme.in", "all_locations": "Bengaluru, KA, India", "regions": ["India"],
         "status": "Active", "industry": "Fintech", "batch": "Winter 2024", "url": "https://www.ycombinator.com/companies/acme"},
        {"name": "Gone", "website": "https://gone.in", "all_locations": "Pune, MH, India", "regions": ["India"], "status": "Inactive"},
        {"name": "SF Co", "website": "https://sf.com", "all_locations": "San Francisco, CA, USA", "regions": ["United States"], "status": "Active"},
        {"name": "Mixed", "website": "https://mixed.ai", "all_locations": "San Francisco, CA, USA; Gurugram, HR, India",
         "regions": ["India"], "status": "Active"},
    ]
    got = sources.parse_yc(yc)
    assert [r["name"] for r in got] == ["Acme", "Mixed"]
    assert got[0]["city"] == "Bengaluru" and got[0]["sector"] == "fintech"
    assert got[0]["source"] == "Y Combinator (Winter 2024)"
    assert got[1]["city"] == "Delhi NCR"


ANTLER = """
<article class="company_wrap" data-ph-capture-attribute-company="Aignosis" data-filter-item data-filter-country="India"
 data-filter-sectors="Healthcare|AI" data-filter-year="2023"><a class="company_visual" href="https://www.aignosis.in/">x</a></article>
<article class="company_wrap" data-ph-capture-attribute-company="AIFluence" data-filter-item data-filter-country="Kenya"
 data-filter-sectors="Marketing"><a class="company_visual" href="http://ai-fluence.com/">x</a></article>
"""


def test_antler_keeps_india_only():
    got = sources.parse_antler(ANTLER)
    assert got == [{"name": "Aignosis", "website": "aignosis.in", "city": "", "sector": "healthtech",
                    "source": "Antler portfolio (India)", "source_url": sources.ANTLER_URL}]


PORTFOLIO = """
<a href="https://www.fundx.in/about">About</a>
<a href="https://convin.ai/" aria-label="Convin"><img src="x.png"></a>
<a href="https://heyaway.ai"><img alt="Heyaway logo" src="y.png"></a>
<a href="https://economictimes.indiatimes.com/">ET</a>
<a href="https://news.example.com/2024/fundx-backs-acme">news story</a>
<a href="https://www.linkedin.com/company/acme">in</a>
<a href="https://opaque.io/">Visit website</a>
<a href="https://convin.ai">Convin again</a>
"""


def test_portfolio_links_become_candidates():
    got = sources.parse_portfolio(PORTFOLIO, "FundX", "https://www.fundx.in/portfolio")
    assert [(r["name"], r["website"]) for r in got] == [("Convin", "convin.ai"), ("Heyaway", "heyaway.ai"),
                                                        ("", "opaque.io")]
    assert got[0]["source"] == "FundX portfolio"


def test_city_counts_mentions():
    assert sources.city_of("Offices in Bangalore and Mumbai. HQ: Bengaluru") == "Bengaluru"
    assert sources.city_of("Sector 44, Gurugram, Haryana") == "Delhi NCR"
    assert sources.city_of("Remote first") == ""


def test_merge_dedupes_and_skips_known():
    rows = [
        {"name": "Convin", "website": "convin.ai", "city": "", "sector": "", "source": "A portfolio", "source_url": "u1"},
        {"name": "", "website": "convin.ai", "city": "Bengaluru", "sector": "saas", "source": "B portfolio", "source_url": "u2"},
        {"name": "Razorpay", "website": "razorpay.in", "city": "", "sector": "", "source": "A portfolio", "source_url": "u1"},
        {"name": "Old", "website": "known.in", "city": "", "sector": "", "source": "A portfolio", "source_url": "u1"},
    ]
    got = discover.merge(rows, sites={"known.in"}, names={"razorpay"})
    assert got == [{"name": "Convin", "website": "convin.ai", "city": "Bengaluru", "sector": "saas",
                    "source": "A portfolio; B portfolio", "source_url": "u1 u2"}]


def test_site_name():
    assert site_name('<meta property="og:site_name" content="Heyaway"><title>x</title>') == "Heyaway"
    assert site_name("<title>Convin | Conversation intelligence</title>") == "Convin"


def _probed(**kw):
    base = {"name": "Acme", "website": "acme.in", "city": "", "sector": "", "source": "FundX portfolio",
            "source_url": "u", "reachable": "yes", "careers_url": "https://acme.in:443/careers", "notes": "",
            "site_name": "Acme Inc", "home_city": "Pune", "redirect_to": "", "parked": "", "confidence": "high"}
    return {**base, **kw}


def test_finalize_rules():
    row, why = finalize.decide(_probed())
    assert why == "" and row["city"] == "Pune" and row["careers_url"] == "https://acme.in/careers"
    assert "city from the company's homepage" in row["notes"]
    assert finalize.decide(_probed(redirect_to="bigco.com"))[1].startswith("site now redirects to bigco.com")
    assert finalize.decide(_probed(parked="yes"))[1] == "domain is parked or for sale"
    assert finalize.decide(_probed(reachable="", notes="homepage not reachable (HTTP 404)"))[0] is None
    yc, _ = finalize.decide(_probed(reachable="", notes="homepage not reachable (HTTP 403)", source="Y Combinator (Summer 2023)"))
    assert yc and "not verified" in yc["notes"]
    named, _ = finalize.decide(_probed(name=""))
    assert named["name"] == "Acme Inc"
