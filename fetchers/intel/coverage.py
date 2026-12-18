"""How complete a company's brief is: for each thing a job seeker wants to know,
the best label any source gave it, or None when nothing was found."""

from __future__ import annotations

# What a complete brief answers, and the claim fields that answer each.
ITEMS = {
    "what_it_sells": ["what_it_sells"],
    "customers": ["customers", "named_customers"],
    "products": ["products"],
    "legal_entity": ["cin", "legal_name", "ld_legal_name"],
    "founded": ["founded", "ld_founded", "wd_founded", "wp_founded", "news_founded", "ws_founded"],
    "founders": ["founders", "ld_founder", "wd_founder", "wp_founder", "news_founder"],
    "team_size": ["team_size", "ld_employees", "wd_employees", "wp_employees", "ws_team_size"],
    "headquarters": ["offices", "wd_hq", "ws_hq"],
    "funding": ["funding_round", "ws_total_funding", "ws_last_round", "listed", "wd_listed"],
    "investors": ["investors", "wd_investor"],
    "profiles": ["profile_link"],
}
EXTRA = ("news", "jobs")       # counted from their own tables
RANK = {"verified": 0, "reported": 1, "estimate": 2}


def coverage(claims: list[tuple[str, str]], news: int, jobs: int, has_board: bool) -> tuple[dict, float]:
    """claims: (field, label) of the company's current claims with a value.
    Returns ({item: best label or None}, score). Jobs count only when the
    company has a job board we can read; otherwise they aren't expected."""
    best: dict[str, str | None] = {}
    for item, fields in ITEMS.items():
        labels = [label for f, label in claims if f in fields and label in RANK]
        best[item] = min(labels, key=RANK.get) if labels else None
    best["news"] = "reported" if news else None
    if has_board:
        best["jobs"] = "verified" if jobs else None
    found = sum(1 for v in best.values() if v)
    return best, round(found / len(best), 3)
