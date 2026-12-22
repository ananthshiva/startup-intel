import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.sitefacts import (  # noqa: E402
    candidate_links, check_consistency, decode_cin, entity_names, fetch_site, profile_links, site_claims,
)

HOME = """<html><head>
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
 {"@type":"WebSite","name":"Nexora"},
 {"@type":"Organization","name":"Nexora","legalName":"Nexora Technologies Private Limited",
  "foundingDate":"2016-04-01","founder":[{"@type":"Person","name":"Asha Rao"},{"@type":"Person","name":"Vikram Iyer"}],
  "numberOfEmployees":{"@type":"QuantitativeValue","minValue":201,"maxValue":500},
  "sameAs":["https://www.linkedin.com/company/nexora"]}]}</script>
</head><body>
<h1>Billing for small businesses</h1>
<a href="/about-us">About us</a> <a href="/careers">Careers</a>
<a href="https://nexora.in/privacy-policy">Privacy Policy</a> <a href="/terms?ref=footer">Terms</a>
<a href="https://other.com/privacy">Partner privacy</a>
<a href="https://www.linkedin.com/company/nexora/">LinkedIn</a>
<a href="https://twitter.com/intent/tweet?text=hi">Share</a> <a href="https://x.com/nexorahq">X</a>
<a href="https://play.google.com/store/apps/details?id=in.nexora.app&hl=en">Get the app</a>
<footer><p>© 2025 Nexora. All rights reserved.</p></footer>
</body></html>"""

PRIVACY = """<html><body><h1>Privacy policy</h1>
<p>This policy applies to the services of Nexora Technologies Private Limited (CIN: U72900KA2016PTC094321),
a company incorporated under the Companies Act, 2013.</p></body></html>"""


def fake_fetcher(pages):
    def f(url):
        key = url.replace("https://", "").rstrip("/")
        return (url, pages[key]) if key in pages else None
    return f


def test_decode_cin():
    c = decode_cin("U72900KA2016PTC094321")
    assert (c.listed, c.state, c.year, c.kind) == (False, "Karnataka", 2016, "private limited company")
    assert decode_cin("L65990MH1994PLC080451").listed
    assert decode_cin("U72900ZZ2016PTC094321") is None      # no such state
    assert decode_cin("U72900KA2999PTC094321") is None      # future year
    assert decode_cin("U72900KA2016XYZ094321") is None      # no such class


def test_entity_names():
    assert entity_names("Copyright © 2025 Kiranakart Technologies Pvt. Ltd. All rights reserved") == [
        "Kiranakart Technologies Pvt. Ltd."]
    assert entity_names("services of Nexora Technologies Private Limited (CIN: U7...)") == [
        "Nexora Technologies Private Limited"]
    assert entity_names("We are limited by nothing") == []
    assert entity_names("© 2025 Pvt. Ltd. All rights reserved") == []


def test_candidate_links_prefers_footer_pages_on_the_same_site():
    links = candidate_links(HOME, "https://nexora.in/")
    assert links[:2] == ["https://nexora.in/terms", "https://nexora.in/privacy-policy"]
    assert "https://nexora.in/about-us" in links
    assert not any("other.com" in u or "careers" in u for u in links)


def test_profile_links_skip_share_buttons():
    got = dict(profile_links(HOME))
    assert got["LinkedIn"] == "https://www.linkedin.com/company/nexora"
    assert got["X"] == "https://x.com/nexorahq"
    assert got["Google Play"].startswith("https://play.google.com/store/apps/details?id=in.nexora.app")


def test_site_claims_end_to_end():
    pages = fetch_site("nexora.in", fetcher=fake_fetcher({
        "nexora.in": HOME, "nexora.in/privacy-policy": PRIVACY}), pause=0)
    assert [u for u, _ in pages] == ["https://nexora.in", "https://nexora.in/privacy-policy"]
    claims, rejected, texts = site_claims("nexora", "Nexora", pages)
    by = {}
    for c in claims:
        by.setdefault(c.field, []).append(c.value)
    assert by["cin"] == ["U72900KA2016PTC094321"]
    assert by["legal_name"] == ["Nexora Technologies Private Limited"]
    assert by["ld_founded"] == ["2016"]
    assert by["ld_founder"] == ["Asha Rao", "Vikram Iyer"]
    assert by["ld_employees"] == ["201-500 employees"]
    assert by["ld_legal_name"] == ["Nexora Technologies Private Limited"]
    assert len(by["profile_link"]) == 3
    cin = next(c for c in claims if c.field == "cin")
    assert "CIN: U72900KA2016PTC094321" in cin.quote and cin.source_url.endswith("/privacy-policy")
    assert all(c.label == "verified" and c.source_url in texts for c in claims)
    assert check_consistency(claims) == []
    assert not rejected


def test_consistency_flags_a_mismatch():
    pages = [("https://x.in", PRIVACY.replace("Private Limited", "Limited"))]
    claims, _, _ = site_claims("nexora", "Nexora", pages)
    assert any("private limited company" in w for w in check_consistency(claims))


def test_no_site_no_claims():
    assert fetch_site("gone.in", fetcher=lambda u: None) == []
    assert site_claims("x", "X", [])[0] == []


def test_cin_inside_script_data():
    raw = ('<html><body><div id="root"></div><script>self.__next_f.push([1,"{\\"footer\\":\\"© 2025 Zentro Labs '
           'Private Limited | CIN: U62099KA2021PTC145678\\"}"])</script></body></html>')
    claims, rejected, _ = site_claims("zentro", "Zentro", [("https://zentro.in", raw)])
    by = {c.field: c.value for c in claims}
    assert by["cin"] == "U62099KA2021PTC145678"
    assert by["legal_name"] == "Zentro Labs Private Limited"
    assert not rejected


def test_brand_in_legal_name_is_skipped():
    from intel.sitefacts import ld_facts
    assert ld_facts({"legalName": "Unacademy"}) == []
    assert ld_facts({"legalName": "Fyle Inc."}) == [("ld_legal_name", "Fyle Inc.", "legalName: Fyle Inc.")]
