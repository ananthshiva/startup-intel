import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.pages import page_text  # noqa: E402
from intel.profile import FIELDS, to_claims  # noqa: E402

PAGES = [("https://nexora.example/", "Nexora builds billing software for small businesses.\n"
          "Trusted by Zomato and Swiggy.\nOur products: Nexora Pay, Nexora Books.")]


def run(result):
    return list(to_claims("nexora", PAGES, result, "test"))


def test_keeps_supported_and_rejects_invented():
    out = run({
        "what_it_sells": [{"value": "Billing software for small businesses",
                           "quote": "Nexora builds billing software for small businesses.", "page": 0}],
        "named_customers": [
            {"value": "Zomato", "quote": "Trusted by Zomato and Swiggy.", "page": 0},
            {"value": "Flipkart", "quote": "Trusted by Zomato and Swiggy.", "page": 0},     # invented name
            {"value": "Ola", "quote": "Trusted by Ola.", "page": 0},                        # invented quote
        ],
        "products": [{"value": "Nexora Pay", "quote": "Our products: Nexora Pay, Nexora Books.", "page": 7}],
    })
    kept = [c for c, _ in out if c]
    reasons = [r for _, r in out if r]
    assert [c.value for c in kept if c.label == "verified"] == ["Billing software for small businesses", "Zomato"]
    assert any("Flipkart" in r for r in reasons)
    assert any("does not appear" in r for r in reasons)
    assert any("bad page number" in r for r in reasons)
    unavailable = {c.field for c in kept if c.label == "unavailable"}
    assert unavailable == set(FIELDS) - {"what_it_sells", "named_customers"}
    assert all(c.source_name == "Company website" for c in kept if c.label == "verified")


def test_empty_result_is_all_unavailable():
    out = run({})
    assert {c.field for c, _ in out} == set(FIELDS)
    assert all(c.label == "unavailable" for c, _ in out)


def test_page_text_strips_scripts_and_keeps_meta():
    raw = ('<html><head><meta name="description" content="Payments for India">'
           '<script>var x=1</script></head><body><p>Hello world here</p><p>Hello world here</p></body></html>')
    t = page_text(raw)
    assert "Payments for India" in t and "var x" not in t and t.count("Hello world here") == 1


def test_homepage_description_becomes_a_verified_claim(monkeypatch):
    import io
    from intel import pages
    from intel.profile import description_claim

    class Resp(io.BytesIO):
        status = 200
        headers = {"Content-Type": "text/html; charset=utf-8"}

        def geturl(self):
            return "https://acme.in/"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    html_doc = ('<html><head><meta name="description" content="Home">'
                '<meta property="og:description" content="Acme builds payroll software for Indian small '
                'businesses &amp; their accountants."></head></html>')
    monkeypatch.setattr(pages.urllib.request, "urlopen", lambda req, timeout: Resp(html_doc.encode()))
    url, text = pages.homepage_description("acme.in")
    assert url == "https://acme.in/"
    assert text == "Acme builds payroll software for Indian small businesses & their accountants."   # 'Home' is too short
    c = description_claim("acme", url, text, "Acme")
    assert (c.field, c.label, c.value, c.quote, c.extraction_method) == (
        "what_it_sells", "verified", text, text, "meta-description")
