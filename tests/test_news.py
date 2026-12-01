import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.news import categorise, parse_feed  # noqa: E402

FEED = """<?xml version="1.0"?><rss><channel>
<item><title>Zeta raises $250 million in Series D led by SoftBank - Entrackr</title>
  <link>https://news.example/1</link><pubDate>Tue, 04 Nov 2026 08:00:00 GMT</pubDate><source url="x">Entrackr</source></item>
<item><title>Zeta lays off 80 employees in restructuring - Inc42</title>
  <link>https://news.example/2</link><pubDate>Mon, 03 Nov 2026 08:00:00 GMT</pubDate><source url="x">Inc42</source></item>
<item><title>Catherine Zeta-Jones stars in new film - Variety</title>
  <link>https://news.example/3</link><pubDate>Mon, 03 Nov 2026 08:00:00 GMT</pubDate><source url="x">Variety</source></item>
<item><title>Zetaland tourism grows - Daily</title>
  <link>https://news.example/4</link><pubDate>Mon, 03 Nov 2026 08:00:00 GMT</pubDate><source url="x">Daily</source></item>
</channel></rss>"""


def test_parse_feed_filters_and_categorises():
    items = parse_feed(FEED, "Zeta")
    assert not parse_feed(FEED.replace("Zeta raises", "at a zeta raises"), "Glance")
    titles = [i.title for i in items]
    assert "Zeta raises $250 million in Series D led by SoftBank" in titles
    assert not any("Zetaland" in t or "Zeta-Jones" in t for t in titles)
    funding = next(i for i in items if i.category == "funding")
    assert funding.amount == "$250 million" and funding.outlet == "Entrackr"
    assert any(i.category == "layoffs" for i in items)


def test_categorise_examples():
    assert categorise("Razorpay acquires POSTMAN-like startup for ₹120 crore") == ("acquisition", "₹120 crore")
    assert categorise("Groww CFO steps down")[0] == "leadership"
    assert categorise("Meesho posts ₹1,200 crore revenue in FY25") == ("financials", "₹1,200 crore")
    assert categorise("CRED launches new card")[0] == "other"
