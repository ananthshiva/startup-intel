import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.articles import Article, agreed_founding, ambiguous, evidence, founding_facts, inc42_search, match, paragraphs  # noqa: E402
from intel.funding import check_item, quote_for  # noqa: E402

ZEPTO = Article(
    "Quick Commerce Unicorn Raises $350 Mn", "https://inc42.com/buzz/x/", "Inc42", None,
    paragraphs("<p>Quick commerce unicorn Zepto has raised $350 Mn in a Series G round led by Motilal Oswal, "
               "with participation from Kotak and Mirae Asset.</p><p>Also read: something else entirely here today</p>"
               "<p>Founded in 2021 by Aadit Palicha and Kaivalya Vohra, Zepto delivers groceries in 10 minutes.</p>"))


def test_paragraphs_drop_boilerplate():
    assert len(ZEPTO.paragraphs) == 2


def test_match_on_lead_when_headline_omits_the_name():
    m = match(ZEPTO, "Zepto", "zeptonow.com", [], [])
    assert m and m.category == "funding" and m.lead.startswith("Quick commerce unicorn Zepto")
    assert m.evidence is None


def test_namesake_needs_evidence():
    a = Article("October Funding Report: Startups Raise $1 Bn", "https://inc42.com/r/", "Inc42", None,
                ["Indian startups raised $1 Bn in October across 80 deals, led by fintech and quick commerce."])
    assert ambiguous("October", a.paragraphs[0])
    assert match(a, "October", "october.eu", [], []) is None
    river = Article("River Raises $40 Mn", "https://inc42.com/river/", "Inc42", None,
                    ["EV maker River has raised $40 Mn. The river of capital into EVs continues, says Aravind Mani."])
    assert match(river, "River", "rideriver.com", [], []) is None                     # 'river' as a word, no evidence
    m = match(river, "River", "rideriver.com", [], ["Aravind Mani"])
    assert m and m.evidence == "names its founder Aravind Mani"


def test_evidence_kinds():
    t = "Kiranakart Technologies, which runs zeptonow.com, said"
    assert evidence(t, "www.zeptonow.com", [], []) == "names its website zeptonow.com"
    assert evidence(t, "zepto.co", ["Kiranakart Technologies Pvt Ltd"], []) == "names its legal entity Kiranakart Technologies"
    assert evidence(t, "zepto.co", [], ["Aadit"]) is None                          # one word is too weak


def test_founding_facts():
    lead = "\n".join(ZEPTO.paragraphs)
    got = founding_facts(lead, "Zepto")
    assert ("news_founded", "2021", ZEPTO.paragraphs[1]) in got
    assert [v for f, v, _ in got if f == "news_founder"] == ["Aadit Palicha", "Kaivalya Vohra"]


def test_inc42_search_parses_and_pages():
    page = [{"date_gmt": "2026-12-01T10:00:00", "link": f"https://inc42.com/{i}/", "title": {"rendered": "Zepto &#8216;x&#8217;"},
             "content": {"rendered": "<p>Zepto said something long enough to count as a paragraph here.</p>"}} for i in range(3)]
    calls = []
    out = inc42_search("Zepto", get=lambda u: calls.append(u) or json.dumps(page))
    assert len(out) == 3 and len(calls) == 1 and out[0].title == "Zepto ‘x’" and out[0].published_at.year == 2026


def test_funding_quote_uses_the_article_when_the_headline_is_thin():
    headline = "Quick Commerce Unicorn Raises $350 Mn"
    lead = ZEPTO.paragraphs[0]
    item = {"status": "raised", "round": "Series G", "amount": "$350 Mn", "investors": ["Motilal Oswal", "Kotak"]}
    clean, why = check_item(item, headline + "\n" + lead)
    assert why is None and clean["round"] == "Series G" and clean["investors"] == ["Motilal Oswal", "Kotak"]
    q = quote_for(clean, headline, lead)
    assert q.startswith(headline + " … ") and "Motilal Oswal" in q
    assert check_item({**item, "investors": ["Sequoia"]}, headline + "\n" + lead)[0] is None
    assert quote_for({"round": "Unspecified", "amount": "$350 Mn", "investors": []}, headline, lead) == headline


def test_founding_needs_the_company_as_subject():
    assert founding_facts("Founded in 2024 by Asha Rao and Vik Iyer, Razorpay-backed Foo builds tools.", "Razorpay") == []
    assert founding_facts("Razorpay, which invested in Bar founded in 2020 by Ram Lal, said", "Razorpay") == []
    got = founding_facts("Razorpay was founded in 2014 by Harshil Mathur and Shashank Kumar.", "Razorpay")
    assert [(f, v) for f, v, _ in got] == [("news_founded", "2014"), ("news_founder", "Harshil Mathur"),
                                           ("news_founder", "Shashank Kumar")]
    got = founding_facts("Bengaluru-based Zluri, founded in 2020 by Ritish Reddy, helps IT teams.", "Zluri")
    assert ("news_founded", "2020") in [(f, v) for f, v, _ in got]


def test_agreed_founding_takes_the_majority_year():
    per = [[("news_founded", "2016", "a")], [("news_founded", "2014", "b"), ("news_founder", "Harshil Mathur", "b")],
           [("news_founded", "2014", "c")], [("news_founder", "Shashank Kumar", "d")]]
    got = [(i, f, v) for i, f, v, _ in agreed_founding(per)]
    assert got == [(1, "news_founded", "2014"), (1, "news_founder", "Harshil Mathur"), (3, "news_founder", "Shashank Kumar")]


def test_founder_names_stop_at_the_sentence_end():
    got = founding_facts("Leena AI was founded in 2015 by Adit Jain and Mayank Goyal. The startup", "Leena AI")
    assert [v for f, v, _ in got if f == "news_founder"] == ["Adit Jain", "Mayank Goyal"]
