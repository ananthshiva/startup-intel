import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "discovery"))
import funding_news as F  # noqa: E402


def test_headline_names_and_small_rounds():
    h = F.parse_headline("Gushwork raises $9 Mn in seed round led by Lightspeed, B Capital")
    assert h["name"] == "Gushwork" and h["stage"] == "seed" and h["usd_mn"] == 9
    h = F.parse_headline("Agritech Startup Agrizy Raises INR 10 Cr In Debt From SIDBI")
    assert h["name"] == "Agrizy" and h["stage"] == "debt" and round(h["usd_mn"], 2) == 1.18
    assert F.parse_headline("Exclusive: Fintech startup Kivi raises $2.5 Mn in pre-Series A round")["name"] == "Kivi"
    assert F.parse_headline("D2C brand The Whole Truth bags Rs 50 Cr")["name"] == "The Whole Truth"
    assert F.parse_headline("Bengaluru-based Meltplan secures $1.2 Mn in pre-seed funding")["stage"] == "pre-seed"
    assert F.parse_headline("SaaS Kivi Raises Seed Funding From Angels")["name"] == "Kivi"


def test_headline_skips_big_rounds_roundups_and_non_names():
    assert F.parse_headline("Wishlink raises $17.5 Mn in Series B from Vertex Ventures") is None
    assert F.parse_headline("Temple raises $54 Mn in maiden round") is None
    assert F.parse_headline("Inc42 Funding Galore: Indian startups raised $200 Mn this week") is None
    assert F.parse_headline("How this founder raises money from angels in seed rounds") is None
    assert F.parse_headline("Kivi raises funding") is None
    assert F.parse_headline("India's deeptech ecosystem raises $1 Bn in Series A rounds") is None


def test_amounts():
    assert F.usd_mn("$500K seed") == 0.5
    assert round(F.usd_mn("Rs 50 Lakh"), 3) == 0.059
    assert F.usd_mn("undisclosed amount") is None


FEED = """<rss><channel>
<item><title>Gushwork raises $9 Mn in seed round - Entrackr</title><link>https://news.google.com/rss/articles/a</link>
<pubDate>Mon, 14 Dec 2026 08:00:00 GMT</pubDate><source url="https://entrackr.com">Entrackr</source></item>
<item><title>Gushwork raises $2 Mn in pre-seed round - Entrackr</title><link>https://news.google.com/rss/articles/b</link>
<pubDate>Mon, 02 Mar 2026 08:00:00 GMT</pubDate><source url="https://entrackr.com">Entrackr</source></item>
<item><title>Acme Raises $1 Mn Seed - Some Blog</title><link>https://news.google.com/rss/articles/c</link>
<pubDate>Mon, 14 Dec 2026 08:00:00 GMT</pubDate><source url="https://someblog.com">Some Blog</source></item>
</channel></rss>"""


def test_feed_keeps_newest_headline_per_startup_from_our_outlets():
    got = F.headlines([FEED])
    assert [(h["name"], h["date"], h["outlet"]) for h in got] == [("Gushwork", "2026-12-14", "entrackr.com")]
    assert got[0]["title"] == "Gushwork raises $9 Mn in seed round"


def test_domain_guesses():
    g = F.domain_guesses("The Whole Truth")
    assert g[0] == "thewholetruth.com" and "thewholetruth.in" in g and "the-whole-truth.com" in g
    assert "kivi.ai" in F.domain_guesses("Kivi AI")


HOME = """<html><head><title>Agrizy | Agri processing marketplace</title></head>
<body><h1>Grow with Agrizy</h1><footer>Agrizy Pvt Ltd, Bengaluru</footer></body></html>"""


def test_website_needs_name_and_india():
    pages = {
        "https://agrizy.com": (200, "https://agrizy.com/", "<title>Agrizy - Tractors Inc, Ohio</title>"),
        "https://agrizy.in": (200, "https://www.agrizy.in/", HOME),
    }
    fetch = lambda url: pages.get(url, (None, url, ""))  # noqa: E731
    assert F.find_website("Agrizy", fetch) == "agrizy.in"
    parked = {"https://kivi.com": (200, "https://kivi.com", "<title>Kivi</title> This domain is for sale. India")}
    assert F.find_website("Kivi", lambda u: parked.get(u, (None, u, ""))) == ""
    moved = {"https://kivi.com": (200, "https://www.amazon.in/s?k=kivi", "<title>Kivi</title> India")}
    assert F.find_website("Kivi", lambda u: moved.get(u, (None, u, ""))) == ""
