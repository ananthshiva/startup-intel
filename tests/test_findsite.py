import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel import findsite  # noqa: E402
from intel.findsite import brand, candidates, domains_in, find_website, names_company  # noqa: E402


def home(title, body="", site_name=""):
    meta = f'<meta property="og:site_name" content="{site_name}">' if site_name else ""
    return f"<html><head><title>{title}</title>{meta}</head><body>{body}</body></html>"


def test_brand_drops_suffixes_and_trailing_ai():
    assert brand("Potpie AI") == "potpie"
    assert brand("Acme Technologies Pvt Ltd") == "acme"
    assert brand("Weekday AI (YC W21)") == "weekday"


def test_candidates_cover_usual_startup_domains():
    c = candidates("Potpie AI")
    assert c[:2] == ["potpie.com", "potpie.ai"]
    assert {"potpie.co.in", "potpieai.com", "getpotpie.com", "potpie-ai.com"} <= set(c)
    assert candidates("X") == []


def test_homepage_must_name_the_company():
    assert names_company("Potpie AI", home("Potpie - AI agents for your codebase"))
    assert names_company("Acme Pvt Ltd", home("Home", site_name="ACME"))
    assert not names_company("Potpie AI", home("Delicious chicken pot pie recipes"))


def test_domains_in_skips_job_sites_and_directories():
    text = "potpie.ai\nlinkedin.com\nen.wikipedia.org\ncrunchbase.com\nwww.potpie.ai"
    assert domains_in(text) == ["potpie.ai"]


def fake_fetch(pages):
    return lambda d: (d, pages[d]) if d in pages else None


def test_search_result_is_used_once_its_homepage_checks_out():
    pages = {"potpie.ai": home("Potpie | AI agents")}
    site, how = find_website("Potpie AI", "Backend Engineer", lambda p: "potpie.ai", fake_fetch(pages))
    assert (site, how) == ("potpie.ai", "search")


def test_search_result_that_doesnt_name_the_company_is_ignored():
    pages = {"someblog.com": home("Ten startups to watch")}
    assert find_website("Zyxwv Labs", None, lambda p: "someblog.com", fake_fetch(pages)) == ("", "")


def test_guess_when_search_is_unavailable():
    pages = {"potpie.ai": home("Potpie - AI agents"), "potpie.com": home("Buy this domain", "potpie.com is for sale")}
    assert find_website("Potpie AI", None, None, fake_fetch(pages)) == ("potpie.ai", "guess")


def test_guess_follows_redirect_to_the_real_domain():
    pages = {"getacme.com": ("acme.in", home("Acme"))}
    assert find_website("Acme", None, None, lambda d: pages.get(d)) == ("acme.in", "guess")


def test_several_unrelated_sites_with_the_name_means_no_guess():
    pages = {"atlas.com": home("Atlas"), "atlas.io": home("Atlas")}
    assert find_website("Atlas", None, None, fake_fetch(pages)) == ("", "")


def test_india_breaks_a_tie_between_guesses():
    pages = {"atlas.com": home("Atlas"), "atlas.io": home("Atlas", "Offices in Bengaluru")}
    assert find_website("Atlas", None, None, fake_fetch(pages)) == ("atlas.io", "guess")


def test_search_error_falls_back_to_guessing():
    def boom(prompt):
        raise RuntimeError("HTTP 429")
    pages = {"potpie.ai": home("Potpie")}
    assert find_website("Potpie AI", None, boom, fake_fetch(pages)) == ("potpie.ai", "guess")


def test_module_has_a_real_fetcher():
    assert callable(findsite.fetch_home)


def test_multi_word_names_match_joined_or_spaced():
    assert names_company("Blue Stone", home("BlueStone - Jewellery"))
    assert names_company("Blue Stone", home("Blue Stone Jewellery"))
    assert not names_company("Blue Stone", home("Stone and blue tiles"))
