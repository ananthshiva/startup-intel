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
                    "source": "A portfolio; B portfolio", "source_url": "u1 u2", "yc_jobs": ""}]


def test_site_name():
    assert site_name('<meta property="og:site_name" content="Heyaway"><title>x</title>') == "Heyaway"
    assert site_name("<title>Conversation intelligence | Convin</title>", "convin.ai") == "Convin"
    assert site_name("<title>Online Bus Ticket Booking</title>", "yolobus.in") == ""
    assert site_name("<title>Redirecting to Tzar Labs</title>", "epigeneres.com") == ""
    assert site_name("<title>Home</title>", "fundfina.com") == ""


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
    assert named["name"] == "Acme"
    assert finalize.decide(_probed(name="acme", site_name="Acme Labs"))[0]["name"] == "Acme Labs"
    assert finalize.decide(_probed(website="recko.io"))[1] == "acquired by Stripe in 2021"
    yc, _ = finalize.decide(_probed(yc_jobs="https://www.ycombinator.com/companies/acme/jobs", careers_url="", ats=""))
    assert yc["ats"] == "ycombinator" and yc["careers_url"].endswith("/acme/jobs")


FIRST_CHEQUE = """
<div role="listitem" class="portfolio-item w-dyn-item"><a href="https://zipy.ai" target="_blank" class="portfolio-link w-inline-block">
<div class="portfolio-wrapper"><img src="z.png" alt="" class="portfolio-logo"/><div class="portfolio-name">Zipy</div><div class="portfolio-tags">
<div class="tag"><div class="tag-text">Fund 2</div></div><div class="tag white w-condition-invisible"><div class="tag-text">Acquired</div></div>
<div class="tag white w-condition-invisible"><div class="tag-text">Exited</div></div><div class="tag white w-condition-invisible"><div class="tag-text">Closed</div></div></div></div></a></div>
<div role="listitem" class="portfolio-item w-dyn-item"><a href="https://mauna.in" class="portfolio-link w-inline-block"><div class="portfolio-wrapper">
<div class="portfolio-name">Mauna</div><div class="portfolio-tags"><div class="tag"><div class="tag-text">Fund 2</div></div>
<div class="tag white w-condition-invisible"><div class="tag-text">Acquired</div></div><div class="tag white"><div class="tag-text">Closed</div></div></div></div></a></div>
"""

AXILOR = """<li> <a href="https://locofast.com/" target="new" class="box-link" data-tooltip="B2B cloud factory"> <div class="portbox"> <figure>
<img src="locofast.jpg" class="img-fluid" alt="Locofast logo"> </figure> </div> <figcaption> <h3 class="h4">LOCOFAST*</h3> <h4 class="h5">Apparels</h4>
</figcaption> </a> </li>"""

HUDDLE = """<a href="https://boldcare.in/" class="single-portfolio-content-wrapper" target="_blank"> <div class="single-portfolio-name"> <h4>Bold Care</h4>
<p class="portfolio-category">Consumer/D2C</p> <p class="portfolio-description">Men's health brand</p></div></a>"""


def test_portfolio_names_and_closed_companies():
    got = sources.parse_portfolio(FIRST_CHEQUE, "First Cheque", "https://www.firstcheque.vc/portfolio")
    assert [(r["name"], r["website"]) for r in got] == [("Zipy", "zipy.ai")]   # Mauna is tagged Closed
    got = sources.parse_portfolio(AXILOR, "Axilor", "https://www.axilor.com/portfolio")
    assert got[0]["name"] == "Locofast"
    got = sources.parse_portfolio(HUDDLE, "Huddle", "https://www.huddle.work/portfolio")
    assert got[0]["name"] == "Bold Care"


def test_yc_skips_nonprofits_and_strips_tracking():
    yc = [{"name": "100x", "website": "https://100x.bot?utm_source=yc", "all_locations": "Bengaluru, KA, India",
           "regions": ["India"], "status": "Active"},
          {"name": "Charity", "website": "https://charity.org", "all_locations": "Pune, MH, India", "regions": ["India"],
           "status": "Active", "nonprofit": True}]
    assert [(r["name"], r["website"]) for r in sources.parse_yc(yc)] == [("100x", "100x.bot")]


def test_tidy_name():
    assert finalize.tidy_name("www.farmdidi.com", "farmdidi.com", "www.farmdidi.com") == "Farmdidi"
    assert finalize.tidy_name("www.farmdidi.com", "farmdidi.com", "FarmDidi") == "FarmDidi"
    assert finalize.tidy_name("biggies_burger", "biggiesburger.com", "") == "Biggies Burger"
    assert finalize.tidy_name("Boharr Fintech Pvt. Ltd", "boharr.com", "") == "Boharr Fintech"
    assert finalize.tidy_name("Zypp Electric", "zypp.app", "Zypp") == "Zypp Electric"


import to_site  # noqa: E402


def _listed(**kw):
    base = {"name": "Acme", "website": "acme.in", "city": "Pune", "sector": "saas", "careers_url": "https://acme.in/careers",
            "ats": "ashby", "slug": "acme", "board_url": "https://jobs.ashbyhq.com/acme", "api_confirmed": "yes",
            "notes": "", "source": "Antler portfolio (India)"}
    return {**base, **kw}


def test_to_site_adds_every_startup_but_syncs_only_trusted_boards():
    site = [{"slug": "razorpay", "name": "Razorpay", "website": "razorpay.com", "ats": "greenhouse", "board": "razorpay"}]
    listed = [
        _listed(),                                                                         # linked from its site
        _listed(name="Razorpay", website="razorpay.com", ats="greenhouse", slug="razorpay"),   # already on the site
        _listed(name="Juno", website="juno.finance", slug="juno", notes="slug guess; board name 'Juno'"),
        _listed(name="Clueso", website="clueso.io", slug="clueso", notes="slug guess; India"),
        _listed(name="Butter", website="butter.money", slug="butter", notes="slug guess; India"),
        _listed(name="Tiny", website="tiny.in", ats="keka", slug="tiny"),                   # board the site can't sync
    ]
    checks = {"juno.finance": "rejected", "clueso.io": "likely", "butter.money": "likely"}
    got = to_site.new_rows(listed, site, checks)
    assert [(r["slug"], r["ats"], r["board"]) for r in got] == [
        ("acme", "ashby", "acme"), ("juno", "", ""), ("clueso", "ashby", "clueso"), ("butter", "", ""), ("tiny", "", "")]
    rest = to_site.directory(listed, site + got, checks)
    assert [x["n"] for x in rest] == ["Acme", "Butter", "Clueso", "Juno", "Razorpay", "Tiny"]
    assert {x["n"]: x["l"] for x in rest}["Razorpay"] == "razorpay"          # every row links to its brief
    assert {x["n"]: x["y"] for x in rest} == {"Acme": 1, "Butter": 0, "Clueso": 1, "Juno": 0, "Razorpay": 1, "Tiny": 0}
    juno = next(x for x in rest if x["n"] == "Juno")
    assert juno["b"] == "" and juno["j"] == "https://acme.in/careers"   # its own careers page, not the other company's board
    assert to_site.new_rows(listed, site + got, checks) == []           # re-run adds nothing


def test_one_word_names_get_a_narrower_news_search():
    assert to_site.news_query("Swift") == '"Swift" (startup OR founder OR funding OR raises)'
    assert to_site.news_query("Huddle Up") == ""


def _bsm_page(companies: list[dict], roles: dict) -> str:
    """The homepage's shape: the data streamed as escaped self.__next_f chunks, split mid-object."""
    import json
    payload = '9:["$","div",null,{"initial":' + json.dumps({"companies": companies, "roles": roles}) + "}]\n"
    half = len(payload) // 2
    chunks = [payload[:half], payload[half:]]
    return "<html><body>" + "".join(
        f"<script>self.__next_f.push([1,{json.dumps(c)}])</script>" for c in chunks) + "</body></html>"


def test_bangalore_startup_map_keeps_startups_with_hiring_info():
    co = lambda **k: {"name": "X", "slug": "x", "kind": "startup", "stage": "Seed", "sector": "SaaS",
                      "tags": [], "area": "HSR Layout", "website": "https://x.com", "founded_year": "$undefined", **k}
    companies = [
        co(name="Quiet", slug="quiet", website="https://www.quiet.in", sector="Edtech"),
        co(name="Atlan", slug="atlan", website="https://atlan.com/?ref=map"),
        co(name="Accel India", slug="accel-india", kind="vc", website="https://accel.com"),
        co(name="Old Co", slug="old-co", stage="Acquired", website="https://old.co"),
        co(name="ABB India", slug="abb-india", stage="Public", website="https://abb.com"),
        co(name="Bosch GCC", slug="bosch", stage="$undefined", tags=["GCC", "captive centre"], website="https://bosch.in"),
        co(name="No Site", slug="no-site", website=""),
    ]
    roles = {"atlan": [{"track": "engineering", "seniority": "lead"}, {"track": "engineering", "seniority": "mid"},
                       {"track": "data_ai", "seniority": "senior"}, {"track": "gtm", "seniority": "mid"}],
             "quiet": [{"track": "ops", "seniority": "junior"}],
             "bosch": [{"track": "engineering"}] * 5}
    got = sources.parse_bsm(_bsm_page(companies, roles))
    assert [(r["name"], r["website"]) for r in got] == [("Atlan", "atlan.com"), ("Quiet", "quiet.in")]
    atlan = got[0]
    assert atlan["city"] == "Bengaluru" and atlan["sector"] == "saas"
    assert atlan["source"] == "Bangalore Startup Map"
    assert atlan["source_url"] == "https://www.bangalorestartupmap.com/company/atlan"
    assert (atlan["bsm_roles"], atlan["bsm_engineering_roles"]) == (4, 2)
    assert atlan["bsm_hiring"] == "4 open roles: 2 engineering, 1 data & AI"
    assert got[1]["bsm_hiring"] == "1 open role" and got[1]["bsm_engineering_roles"] == ""


def test_bangalore_startup_map_hiring_goes_into_notes():
    row, _ = finalize.decide(_probed(source="Bangalore Startup Map", bsm_hiring="3 open roles: 3 engineering"))
    assert "Bangalore Startup Map lists 3 open roles: 3 engineering" in row["notes"]


def test_known_does_not_count_earlier_discoveries_copied_to_the_site(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/startups_india.csv").write_text(
        "name,website,source\nRazorpay,razorpay.com,seed list\nConvin,convin.ai,Antler portfolio (India)\n")
    (tmp_path / "data/companies.csv").write_text(
        "slug,name,website\nrazorpay,Razorpay,razorpay.com\nconvin,Convin,convin.ai\nzerodha,Zerodha,zerodha.com\n")
    sites, names = discover.known(tmp_path)
    assert sites == {"razorpay.com", "zerodha.com"}
    assert "convin" not in names
