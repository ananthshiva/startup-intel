import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.claims import Claim, check_claim  # noqa: E402
from intel.wikipedia import clean, facts, infobox, uses_wikidata_website, website_matches  # noqa: E402

TEXT = """Some intro {{Short description|Indian company}}
{{Infobox company
| name = Nexora Technologies
| founded = {{Start date and age|2016|05}}
| founders = {{ubl|[[Priya Rao]]|Arjun Mehta}}
| num_employees = 1,200<ref>{{cite web|url=x}}</ref>
| num_employees_year = 2025
| revenue = {{increase}} {{INR}}450 crore (FY25)<ref name=a/>
| website = {{URL|https://www.nexora.in}}
}}
'''Nexora''' is a company."""


def test_infobox_and_facts():
    box = infobox(TEXT)
    assert website_matches(box, "nexora.in") and not website_matches(box, "nexora.com")
    f = facts(box)
    assert ("wp_founder", "Priya Rao", "founders = Priya Rao; Arjun Mehta") in f
    assert ("wp_founder", "Arjun Mehta", "founders = Priya Rao; Arjun Mehta") in f
    assert ("wp_founded", "2016", "founded = 2016 05") in f or any(x[:2] == ("wp_founded", "2016") for x in f)
    emp = next(x for x in f if x[0] == "wp_employees")
    assert emp[1] == "1,200 (2025)"
    rev = next(x for x in f if x[0] == "wp_revenue")
    assert rev[1] == "₹450 crore (FY25)"


def test_facts_pass_quote_check():
    for field, value, quote in facts(infobox(TEXT)):
        check_claim(Claim("nexora", field, value, "reported", "wikipedia", "https://en.wikipedia.org/wiki/N",
                          "Wikipedia", quote), subject="Nexora")


def test_clean_links_and_lists():
    assert clean("[[Kunal Shah (entrepreneur)|Kunal Shah]]") == "Kunal Shah"
    assert clean("{{plainlist|\n* A\n* B}}") == "A; B"


def test_official_url_template_counts_as_wikidata_website():
    box = infobox("{{Infobox company\n| name = X\n| website = {{Official URL}}\n}}")
    assert uses_wikidata_website(box) and not website_matches(box, "x.com")
