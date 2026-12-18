import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fetchers"))
from intel.websearch import Grounded, agreement, facts, parse_response  # noqa: E402

TEXT = ("TEAM_SIZE: 201-500 employees\nHEADQUARTERS: Bengaluru, Karnataka\nFOUNDED: 2016\n"
        "TOTAL_FUNDING: $45M\nLAST_ROUND: Series B\n")


def span(line):
    start = len(TEXT.encode()[:TEXT.encode().find(line.encode())])
    return {"segment": {"startIndex": start, "endIndex": start + len(line.encode()), "text": line}}


def response(supports):
    return {"candidates": [{"content": {"parts": [{"text": TEXT}]}, "groundingMetadata": {
        "groundingChunks": [{"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/a", "title": "linkedin.com"}},
                            {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/b", "title": "crunchbase.com"}},
                            {"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/c", "title": "tracxn.com"}}],
        "groundingSupports": supports}}]}


def test_keeps_only_lines_grounded_in_linkedin_or_crunchbase():
    g = parse_response(response([
        {**span("TEAM_SIZE: 201-500 employees"), "groundingChunkIndices": [0]},
        {**span("HEADQUARTERS: Bengaluru, Karnataka"), "groundingChunkIndices": [0, 2]},   # mixed: dropped
        {**span("FOUNDED: 2016"), "groundingChunkIndices": [1]},
        {**span("TOTAL_FUNDING: $45M"), "groundingChunkIndices": [2]},                     # other site: dropped
    ]), "gemini-test")
    kept, dropped = facts(g)
    assert [(f.field, f.value, f.site) for f in kept] == [
        ("ws_team_size", "201-500 employees", "linkedin.com"), ("ws_founded", "2016", "crunchbase.com")]
    assert kept[0].uri.endswith("/a") and kept[0].quote == "TEAM_SIZE: 201-500 employees"
    reasons = " ".join(dropped)
    assert "another site" in reasons and "not grounded" in reasons   # LAST_ROUND had no support at all


def test_unknown_and_badly_shaped_values_are_dropped():
    g = Grounded("TEAM_SIZE: UNKNOWN\nFOUNDED: around 2016\n", [{"title": "linkedin.com"}],
                 [{"start": 0, "end": 40, "text": "", "chunks": [0]}], "m")
    kept, dropped = facts(g)
    assert kept == [] and any("shape" in d for d in dropped)


def test_agreement_with_other_sources():
    g = parse_response(response([{**span("FOUNDED: 2016"), "groundingChunkIndices": [1]}]), "m")
    f = facts(g)[0][0]
    assert agreement(f, {"news articles": ["2016"], "Wikidata": ["2015"]}) == "agrees with news articles"
    assert agreement(f, {"its CIN (year of incorporation)": ["2015"]}) == "differs from its CIN (year of incorporation)"
    assert agreement(f, {}) is None
