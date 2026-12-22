import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.coverage import ITEMS, coverage  # noqa: E402


def test_best_label_per_item_and_score():
    claims = [("ld_founded", "verified"), ("news_founded", "reported"), ("ws_team_size", "reported"),
              ("cin", "verified"), ("funding_round", "reported")]
    cov, score = coverage(claims, news=3, jobs=0, has_board=False)
    assert cov["founded"] == "verified" and cov["team_size"] == "reported" and cov["legal_entity"] == "verified"
    assert cov["founders"] is None and "jobs" not in cov
    assert score == round(5 / (len(ITEMS) + 1), 3)          # 4 items + news, out of the items plus news


def test_jobs_expected_only_with_a_board():
    cov, _ = coverage([], news=0, jobs=0, has_board=True)
    assert cov["jobs"] is None
    cov, score = coverage([], news=0, jobs=4, has_board=True)
    assert cov["jobs"] == "verified" and score > 0
