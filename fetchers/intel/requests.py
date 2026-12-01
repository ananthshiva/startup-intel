"""Pure helpers for processing "add this company" requests (no network)."""

from __future__ import annotations

import re

SUFFIXES = re.compile(r"\b(private|pvt|limited|ltd|llp|inc|corp(oration)?|co|company|technologies|technology|tech|labs|"
                      r"solutions|software|india|services|systems|group|global|hq)\b")
JOB_SITES = re.compile(r"(^|\.)(linkedin\.com|naukri\.com|indeed\.(com|co\.in)|glassdoor\.(com|co\.in)|instahyre\.com|"
                       r"wellfound\.com|foundit\.in|iimjobs\.com|hirist\.(com|tech)|cutshort\.io|google\.com)$")
FETCHABLE = {"greenhouse", "lever", "ashby"}


def norm_name(s: str) -> str:
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\.(com|in|io|ai|co)\b", "", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", "", SUFFIXES.sub(" ", s))


def base_domain(url_or_host: str) -> str:
    h = re.sub(r"^[a-z]+://", "", (url_or_host or "").strip().lower()).split("/")[0].split(":")[0]
    parts = [p for p in h.removeprefix("www.").split(".") if p]
    if len(parts) < 2:
        return ""
    n = 3 if len(parts) > 2 and parts[-2] in {"co", "com", "net", "org", "gov", "ac"} else 2
    return ".".join(parts[-n:])


def usable_website(url_or_host: str | None) -> str:
    d = base_domain(url_or_host or "")
    return "" if not d or JOB_SITES.search(d) else d


def slugify(name: str, taken: set[str]) -> str:
    base = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", SUFFIXES.sub(" ", name.lower()))).strip("-") or "company"
    slug, i = base, 2
    while slug in taken:
        slug, i = f"{base}-{i}", i + 1
    return slug


ALIAS = {"sr": "senior", "jr": "junior", "mgr": "manager", "eng": "engineer", "dev": "developer",
         "swe": "software engineer", "sde": "software engineer"}
TITLE_STOP = {"and", "or", "of", "the", "for", "in", "at", "a", "an", "to", "with", "i", "ii", "iii",
              "remote", "hybrid", "onsite"}


def title_words(t: str) -> set[str]:
    words = [w2 for w in re.findall(r"[a-z0-9+#]+", t.lower()) for w2 in ALIAS.get(w, w).split()]
    return {w for w in words if w not in TITLE_STOP}


def title_score(a: str, b: str) -> float:
    x, y = title_words(a), title_words(b)
    if not x or not y:
        return 0.0
    both = len(x & y)
    return both / (len(x) + len(y) - both)


def best_role(title: str, jobs: list[tuple[int, str]], threshold: float = 0.6) -> int | None:
    scored = sorted(((title_score(title, t), jid) for jid, t in jobs), reverse=True)
    return scored[0][1] if scored and scored[0][0] >= threshold else None
