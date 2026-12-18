import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel import gemini  # noqa: E402


def test_search_quota_is_tried_once_per_model_then_skipped(monkeypatch):
    calls = []

    def quota(req, timeout):
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 429, "quota exceeded", {}, None)

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(gemini, "_CANDIDATES", ["m1", "m2"])
    monkeypatch.setattr(gemini, "_SEARCH_OFF", "")
    monkeypatch.setattr(gemini.urllib.request, "urlopen", quota)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError):
        gemini.search_text("q")
    assert len(calls) == 2                      # one call per model, no retries
    with pytest.raises(RuntimeError, match="skipped"):
        gemini.search_text("q")
    assert len(calls) == 2                      # later requests don't call at all
