"""Week 1 coverage test: how many startups publish jobs on a public ATS board?

For each company in companies.csv it:
  1. Fetches the homepage and common careers paths (/careers, /jobs, ...).
  2. Looks for links to known applicant-tracking systems (ATS) and for
     schema.org JobPosting markup.
  3. For Greenhouse, Lever and Ashby, confirms the board through the public
     API and counts open jobs (and Bengaluru jobs).

Standard library only. Usage:
    python probe_ats.py companies.csv results.csv

Be polite: one request at a time with a short pause, a clear User-Agent,
and no crawling beyond a handful of pages per company.
"""

import csv
import json
import re
import sys
import time
import urllib.error
import urllib.request

UA = "startup-intel-coverage-probe/0.1 (open-source research project)"
PAUSE = 0.7  # seconds between requests
CAREER_PATHS = ["", "/careers", "/careers/", "/jobs", "/join-us", "/company/careers", "/about/careers"]

# ATS name -> regex capturing the board slug from a link
ATS_PATTERNS = {
    "greenhouse": r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)",
    "lever": r"jobs\.(?:eu\.)?lever\.co/([A-Za-z0-9_-]+)",
    "ashby": r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)",
    "workable": r"apply\.workable\.com/([A-Za-z0-9_-]+)",
    "smartrecruiters": r"(?:careers|jobs)\.smartrecruiters\.com/([A-Za-z0-9_-]+)",
    "recruitee": r"([A-Za-z0-9_-]+)\.recruitee\.com",
    "zohorecruit": r"([A-Za-z0-9_-]+)\.zohorecruit\.(?:com|in)",
    "keka": r"([A-Za-z0-9_-]+)\.keka\.com/careers",
    "darwinbox": r"([A-Za-z0-9_-]+)\.darwinbox\.in",
    "freshteam": r"([A-Za-z0-9_-]+)\.freshteam\.com",
    "instahyre": r"instahyre\.com/(?:jobs-at-|job-\d+-)?([A-Za-z0-9_-]+)",
}
BLR = re.compile(r"bengaluru|bangalore", re.I)


def get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return None, ""
    finally:
        time.sleep(PAUSE)


def api_jobs(ats, slug):
    """Return (job_count, bengaluru_count) from a public ATS API, or None."""
    if ats == "greenhouse":
        code, body = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
        if code != 200:
            return None
        jobs = json.loads(body).get("jobs", [])
        locs = [(j.get("location") or {}).get("name", "") for j in jobs]
    elif ats == "lever":
        code, body = get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
        if code != 200 or not body.lstrip().startswith("["):
            return None
        jobs = json.loads(body)
        locs = [(j.get("categories") or {}).get("location", "") for j in jobs]
    elif ats == "ashby":
        code, body = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
        if code != 200:
            return None
        jobs = json.loads(body).get("jobs", [])
        locs = [j.get("location", "") for j in jobs]
    else:
        return None
    return len(jobs), sum(1 for l in locs if BLR.search(l or ""))


def slug_guesses(name, site):
    """Likely board names: 'Pine Labs' / pinelabs.com -> pinelabs, pine-labs, ..."""
    stem = site.split("/")[0].rsplit(".", 1)[0].replace("www.", "")
    words = re.findall(r"[a-z0-9]+", name.lower())
    first = words[0] if words and len(words[0]) >= 4 else ""
    out = [stem.replace(".", ""), "".join(words), "-".join(words), first]
    seen = []
    for s in out:
        if s and s not in seen:
            seen.append(s)
    return seen


def probe(name, site):
    base = "https://" + site.strip().strip("/")
    found, pages_ok, jobposting = {}, 0, False
    for path in CAREER_PATHS:
        code, html = get(base + path)
        if code != 200:
            continue
        pages_ok += 1
        if '"JobPosting"' in html or "'JobPosting'" in html:
            jobposting = True
        for ats, pat in ATS_PATTERNS.items():
            if ats not in found:
                m = re.search(pat, html)
                if m and m.group(1).lower() not in {"embed", "www", "api", "jobs", "careers"}:
                    found[ats] = m.group(1)
    row = {
        "name": name, "website": site, "pages_fetched": pages_ok,
        "ats": "", "slug": "", "api_confirmed": "", "open_jobs": "", "bengaluru_jobs": "",
        "schema_jobposting": "yes" if jobposting else "",
        "all_ats_seen": ";".join(f"{k}:{v}" for k, v in found.items()),
    }
    # Prefer an ATS with a public API we can read.
    for ats in ["greenhouse", "lever", "ashby"] + [a for a in found if a not in ("greenhouse", "lever", "ashby")]:
        if ats in found:
            row["ats"], row["slug"] = ats, found[ats]
            res = api_jobs(ats, found[ats])
            if res is not None:
                row["api_confirmed"] = "yes"
                row["open_jobs"], row["bengaluru_jobs"] = res
            break
    # Careers pages often load board links with JavaScript, which we can't see.
    # Fall back to asking each public API about likely board names.
    if not row["api_confirmed"]:
        for ats in ("greenhouse", "lever", "ashby"):
            for slug in slug_guesses(name, site):
                res = api_jobs(ats, slug)
                if res is not None and res[1] > 0:  # needs a Bengaluru job, to avoid a namesake company
                    row["ats"], row["slug"], row["api_confirmed"] = ats, slug, "yes (guessed name)"
                    row["open_jobs"], row["bengaluru_jobs"] = res
                    break
            if row["api_confirmed"]:
                break
    return row


def main(inp, out):
    with open(inp, newline="", encoding="utf-8") as f:
        companies = list(csv.DictReader(f))
    rows = []
    for i, c in enumerate(companies, 1):
        r = probe(c["name"], c["website"])
        rows.append(r)
        print(f"[{i}/{len(companies)}] {r['name']}: {r['ats'] or '-'} {r['slug']} {r['open_jobs']}", flush=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    reachable = sum(1 for r in rows if r["pages_fetched"])
    api = sum(1 for r in rows if r["api_confirmed"])
    any_ats = sum(1 for r in rows if r["ats"])
    schema = sum(1 for r in rows if r["schema_jobposting"])
    print("\n=== Coverage summary ===")
    print(f"Companies tested:                     {n}")
    print(f"Website reachable:                    {reachable}")
    print(f"Public API board (Greenhouse/Lever/Ashby): {api} ({api / n:.0%})")
    print(f"Any known ATS link found:             {any_ats} ({any_ats / n:.0%})")
    print(f"schema.org JobPosting on site:        {schema} ({schema / n:.0%})")
    print("Plan gate: if public API boards < 40%, lean on the extension and schema.org markup.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "companies.csv",
         sys.argv[2] if len(sys.argv) > 2 else "results.csv")
