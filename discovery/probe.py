"""Step 2: visit each candidate's own website.

Runs the same probe as the expansion list (expansion/probe_expansion.py:
careers page, job board, public ATS API check) and adds what discovery needs:
  * site_name: the company's name as its homepage gives it (og:site_name or <title>),
    used when the source page gave no name,
  * home_city: the Indian city its homepage names most,
  * redirect_to: set when the homepage now redirects to another company's domain
    (often a sign it was acquired or renamed),
  * parked: set when the domain is parked, for sale, or now hosts gambling spam.

Usage: python discovery/probe.py candidates.csv out.csv [shard] [shards]
"""

from __future__ import annotations

import csv
import html as htmllib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "expansion"))
import probe_expansion as E  # noqa: E402
import sources  # noqa: E402
from intel.requests import base_domain  # noqa: E402

PARKED = re.compile(r"domain (?:name )?(?:is|may be) for sale|buy this domain|this domain is parked|"
                    r"parkingcrew|sedoparking|hugedomains|dan\.com/buy", re.I)


SPAM = re.compile(r"\b(slot gacor|slot88|sbobet|togel|judi online|casino online|maxwin)\b", re.I)


def site_name(html: str, site: str = "") -> str:
    """og:site_name, else the part of the <title> that looks like the company's name:
    the segment sharing most with the domain ('Convin | Conversation intelligence' -> 'Convin')."""
    m = (re.search(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)', html, re.I) or
         re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:site_name', html, re.I))
    if m:
        t = " ".join(htmllib.unescape(m.group(1)).split())
        if 1 < len(t) <= 40:
            return t
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if not m:
        return ""
    title = " ".join(htmllib.unescape(m.group(1)).split())
    if re.match(r"(redirect|home\b|welcome|index|untitled|404|just a moment)", title, re.I):
        return ""
    parts = [p.strip() for p in re.split(r"\s+[|–—:-]\s+|\s*\|\s*", title) if p.strip()]
    stem = re.sub(r"[^a-z0-9]", "", site.split(".")[0].lower())

    def overlap(p):
        n = re.sub(r"[^a-z0-9]", "", p.lower())
        return sum(1 for k in range(len(stem) - 2) if stem[k:k + 3] in n) if stem else 0
    best = max(parts, key=overlap, default="")
    if stem and overlap(best) * 2 < len(stem) - 2:
        return ""          # no part of the title looks enough like this company's name
    best = re.split(r"\s+[-–—]\s+|:\s", best)[0].strip()
    return best if 1 < len(best) <= 40 else ""


def homepage_facts(site: str) -> dict:
    code, final, html = E.fetch("https://" + site)
    if code != 200:
        code, final, html = E.fetch("https://www." + site)
    if code != 200:
        return {"site_name": "", "home_city": "", "redirect_to": "", "parked": ""}
    to = base_domain(final)
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    if SPAM.search(html[:300000]):
        return {"site_name": "", "home_city": "", "redirect_to": "", "parked": "yes"}
    return {"site_name": site_name(html, site), "home_city": sources.city_of(re.sub(r"<[^>]+>", " ", text)),
            "redirect_to": to if to and to != base_domain(site) else "",
            "parked": "yes" if PARKED.search(html[:200000]) else ""}


def main(inp, out, shard=0, shards=1):
    companies = list(csv.DictReader(open(inp, newline="", encoding="utf-8")))
    mine = [c for i, c in enumerate(companies) if i % shards == shard]
    rows = []
    for i, c in enumerate(mine, 1):
        facts = homepage_facts(c["website"])
        # The probe guesses job-board slugs from the name, so give it one.
        r = E.probe({**c, "name": c["name"] or facts["site_name"] or c["website"].split(".")[0]})
        r["name"] = c["name"]
        r.update(facts)
        rows.append(r)
        print(f"[{i}/{len(mine)}] {r['name'] or r['site_name']} ({r['website']}): {r['confidence']} "
              f"{r['ats'] or '-'} {r['redirect_to'] and 'redirects to ' + r['redirect_to']}", flush=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["name"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], int(a[2]) if len(a) > 2 else 0, int(a[3]) if len(a) > 3 else 1)
