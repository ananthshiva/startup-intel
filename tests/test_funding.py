import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.funding import check_item, round_text  # noqa: E402
from intel.wikidata import site_variants, venture_text  # noqa: E402

H = "Zeta raises $250 million in Series D led by SoftBank"


def test_keeps_supported_round():
    r, why = check_item({"status": "raised", "round": "Series D", "amount": "$250 million", "investors": ["SoftBank"]}, H)
    assert why is None and round_text(r) == "Series D $250 million · SoftBank"


def test_rejects_invented_investor_and_amount():
    assert check_item({"status": "raised", "round": "Series D", "amount": "$250 million", "investors": ["Sequoia"]}, H)[0] is None
    assert check_item({"status": "raised", "round": "Series D", "amount": "$300 million", "investors": []}, H)[0] is None


def test_round_not_in_headline_becomes_unspecified():
    r, _ = check_item({"status": "raised", "round": "Series C", "amount": "", "investors": []}, "Zeta raises fresh funds")
    assert r["round"] == "Unspecified" and round_text(r) == "Round (details not in headline)"


def test_not_a_raise_skipped():
    assert check_item({"status": "not_a_raise", "round": "Unspecified", "amount": "", "investors": []}, H) == (None, None)


def test_wikidata_helpers():
    assert "<https://www.zeta.tech/>" in site_variants("zeta.tech")
    assert venture_text("A B", {"name": "X", "founded": "2010", "dissolved": "2013", "owners": []}) == \
        "A B also founded X (founded 2010; dissolved 2013)"
    assert venture_text("A B", {"name": "Y", "founded": None, "dissolved": None, "owners": ["Z Corp"]}) == \
        "A B also founded Y (owned by Z Corp)"
