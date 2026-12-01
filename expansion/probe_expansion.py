"""Probe the expansion list: confirm each website, find its careers page and job board.

Reuses the fetch helper, ATS patterns and public-API readers from
coverage/probe_ats.py (unchanged) and adds:
  * the careers URL actually found (a careers link on the homepage, a common
    careers path, or the ATS board itself),
  * a few more ATS patterns (Workday, SuccessFactors, iCIMS, TurboHire, ...),
  * a cautious slug guess on the Greenhouse/Lever/Ashby public APIs when the
    site links no board, accepted only with an India location or a name match,
  * a confidence label: high, medium or uncertain.

Usage: python probe_expansion.py candidates.csv results.csv [shard] [shards]
"""

import csv
import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "coverage"))
import probe_ats as P  # noqa: E402

P.PAUSE = 0.3
EXTRA_ATS = {
    "workday": r"([A-Za-z0-9_-]+)\.(?:wd\d+\.)?myworkdayjobs\.com",
    "successfactors": r"career\d*\.successfactors\.(?:com|eu)/career\?company=([A-Za-z0-9_-]+)",
    "icims": r"([A-Za-z0-9_-]+)\.icims\.com",
    "turbohire": r"([A-Za-z0-9_-]+)\.turbohire\.co",
    "zwayam": r"([A-Za-z0-9_-]+)\.zwayam\.com",
    "kekahire": r"([A-Za-z0-9_-]+)\.kekahire\.com",
    "springrecruit": r"([A-Za-z0-9_-]+)\.springrecruit\.com",
    "notion": r"([A-Za-z0-9_-]+)\.notion\.site",
}
PATTERNS = {**P.ATS_PATTERNS, **EXTRA_ATS}
BOARD_URL = {
    "greenhouse": "https://job-boards.greenhouse.io/{}",
    "lever": "https://jobs.lever.co/{}",
    "ashby": "https://jobs.ashbyhq.com/{}",
    "workable": "https://apply.workable.com/{}",
    "smartrecruiters": "https://careers.smartrecruiters.com/{}",
    "keka": "https://{}.keka.com/careers",
    "darwinbox": "https://{}.darwinbox.in/ms/candidate/careers",
    "freshteam": "https://{}.freshteam.com/jobs",
    "zohorecruit": "https://{}.zohorecruit.in/jobs/Careers",
}
CAREER_LINK = re.compile(r"""href=["']([^"'#]*?(?:career|jobs|join-us|joinus|work-with-us|hiring)[^"'#]*)["']""", re.I)
INDIA = re.compile(r"india|bengaluru|bangalore|mumbai|delhi|gurgaon|gurugram|noida|pune|hyderabad|chennai|kolkata|ahmedabad|jaipur|kochi|remote", re.I)
SKIP_SLUG = {"embed", "www", "api", "jobs", "careers", "app", "static", "cdn", "assets"}


def fetch(url, timeout=15):
    """Like P.get but also returns the final URL after redirects."""
    req = urllib.request.Request(url, headers={"User-Agent": P.UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception:
        return None, url, ""
    finally:
        P.time.sleep(P.PAUSE)


def find_ats(html, found):
    for ats, pat in PATTERNS.items():
        if ats in found:
            continue
        for m in re.finditer(pat, html):
            slug = m.group(1)
            if slug.lower() not in SKIP_SLUG:
                found[ats] = slug
                break


def slug_guesses(name, site):
    base = re.sub(r"[^a-z0-9]", "", name.lower())
    dom = site.split(".")[0].lower()
    return list(dict.fromkeys([base, dom, re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))]))


def guess_board(name, site):
    """Try public APIs with obvious slugs. Returns (ats, slug, jobs, blr, note) or None."""
    for slug in slug_guesses(name, site):
        if not slug:
            continue
        code, _, body = fetch(f"https://boards-api.greenhouse.io/v1/boards/{slug}")
        if code == 200:
            try:
                gh_name = json.loads(body).get("name", "")
            except ValueError:
                gh_name = ""
            res = P.api_jobs("greenhouse", slug)
            if res and re.sub(r"\W", "", gh_name.lower()).startswith(re.sub(r"\W", "", name.lower())[:5]):
                return "greenhouse", slug, *res, f"slug guess; board name '{gh_name}'"
        for ats in ("lever", "ashby"):
            res = P.api_jobs(ats, slug)
            if res and res[0] > 0:
                url = (f"https://api.lever.co/v0/postings/{slug}?mode=json" if ats == "lever"
                       else f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
                _, _, body = fetch(url)
                text = body[:200000]
                if INDIA.search(text):
                    return ats, slug, *res, "slug guess; board has India/remote locations"
    return None


def probe(c):
    name, site = c["name"], c["website"].strip().strip("/")
    row = {**c, "reachable": "", "final_url": "", "careers_url": "", "ats": "", "slug": "",
           "board_url": "", "api_confirmed": "", "open_jobs": "", "bengaluru_jobs": "",
           "schema_jobposting": "", "all_ats_seen": "", "confidence": "", "notes": ""}
    code, final, home = fetch("https://" + site)
    if code != 200:
        code, final, home = fetch("https://www." + site)
    if code != 200:
        row["confidence"] = "uncertain"
        row["notes"] = f"homepage not reachable (HTTP {code})"
        return row
    row["reachable"], row["final_url"] = "yes", final
    found, jobposting = {}, '"JobPosting"' in home
    find_ats(home, found)

    # Careers link from homepage first, then common paths.
    host = urlparse(final).netloc
    candidates = []
    for href in CAREER_LINK.findall(home):
        u = urljoin(final, href)
        if urlparse(u).scheme.startswith("http") and "blog" not in u.lower():
            candidates.append(u)
    candidates = list(dict.fromkeys(candidates))[:3]
    candidates += [f"https://{host}{p}" for p in P.CAREER_PATHS if p]
    for u in candidates:
        code, final_c, html = fetch(u)
        if code != 200 or not html:
            continue
        if not row["careers_url"] and re.search(r"career|job|opening|position|join", html, re.I):
            row["careers_url"] = final_c
        jobposting = jobposting or '"JobPosting"' in html
        find_ats(html, found)
        if row["careers_url"] and found:
            break
    row["schema_jobposting"] = "yes" if jobposting else ""
    row["all_ats_seen"] = ";".join(f"{k}:{v}" for k, v in found.items())

    order = ["greenhouse", "lever", "ashby"] + [a for a in found if a not in ("greenhouse", "lever", "ashby")]
    for ats in order:
        if ats in found:
            row["ats"], row["slug"] = ats, found[ats]
            res = P.api_jobs(ats, found[ats])
            if res is not None:
                row["api_confirmed"] = "yes"
                row["open_jobs"], row["bengaluru_jobs"] = res
            break
    if not row["ats"]:
        g = guess_board(name, site)
        if g:
            row["ats"], row["slug"], row["open_jobs"], row["bengaluru_jobs"], note = g
            row["api_confirmed"] = "yes"
            row["notes"] = note
    if row["ats"] in BOARD_URL:
        row["board_url"] = BOARD_URL[row["ats"]].format(row["slug"])
    if not row["careers_url"] and row["board_url"]:
        row["careers_url"] = row["board_url"]

    if row["notes"].startswith("slug guess"):
        row["confidence"] = "medium"
    elif row["careers_url"] or row["ats"]:
        row["confidence"] = "high"
    else:
        row["confidence"] = "medium"
        row["notes"] = "site reachable; no careers page or job board found"
    return row


def main(inp, out, shard=0, shards=1):
    companies = list(csv.DictReader(open(inp, newline="", encoding="utf-8")))
    mine = [c for i, c in enumerate(companies) if i % shards == shard]
    rows = []
    for i, c in enumerate(mine, 1):
        r = probe(c)
        rows.append(r)
        print(f"[{i}/{len(mine)}] {r['name']}: {r['confidence']} {r['ats'] or '-'} {r['careers_url']}", flush=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], int(a[2]) if len(a) > 2 else 0, int(a[3]) if len(a) > 3 else 1)
