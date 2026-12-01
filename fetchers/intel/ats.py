"""Read open jobs from public ATS job board APIs (Greenhouse, Lever, Ashby).

These endpoints are public and documented for exactly this use: showing a
company's open jobs elsewhere. Every job keeps a link to its original page.
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.request
from dataclasses import dataclass

UA = "startup-intel/0.1 (+https://github.com/ananthshiva/startup-intel)"


@dataclass
class Job:
    external_id: str
    title: str
    location: str | None
    department: str | None
    employment_type: str | None
    description_text: str | None
    compensation: str | None
    posting_url: str
    apply_url: str


def board_api_url(ats: str, board: str) -> str:
    return {
        "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true",
        "lever": f"https://api.lever.co/v0/postings/{board}?mode=json",
        "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true",
    }[ats]


def html_to_text(raw: str | None) -> str | None:
    if not raw:
        return None
    text = html.unescape(raw)               # Greenhouse double-escapes its HTML
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip() or None


def fetch(url: str, tries: int = 3) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
            if body.lstrip()[:1] in "[{":
                return body
            last = ValueError("non-JSON response")   # Lever sometimes returns HTML; retry
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def parse(ats: str, board: str, body: str) -> list[Job]:
    data = json.loads(body)
    jobs: list[Job] = []
    if ats == "greenhouse":
        for j in data.get("jobs", []):
            depts = ", ".join(d["name"] for d in j.get("departments") or [] if d.get("name")) or None
            jobs.append(Job(
                external_id=str(j["id"]), title=j["title"].strip(),
                location=(j.get("location") or {}).get("name"), department=depts, employment_type=None,
                description_text=html_to_text(j.get("content")), compensation=None,
                posting_url=j["absolute_url"], apply_url=j["absolute_url"],
            ))
    elif ats == "lever":
        for j in data:
            cat = j.get("categories") or {}
            parts = [j.get("descriptionPlain") or ""]
            for lst in j.get("lists") or []:
                parts.append(lst.get("text", ""))
                parts.append(html_to_text(lst.get("content")) or "")
            parts.append(j.get("additionalPlain") or "")
            sr = j.get("salaryRange") or {}
            comp = None
            if sr.get("min") and sr.get("max"):
                comp = f"{sr.get('currency', '')} {sr['min']:,}–{sr['max']:,} {sr.get('interval', '')}".strip()
            jobs.append(Job(
                external_id=j["id"], title=j["text"].strip(),
                location=cat.get("location"), department=cat.get("team") or cat.get("department"),
                employment_type=cat.get("commitment"),
                description_text="\n\n".join(p.strip() for p in parts if p and p.strip()) or None,
                compensation=comp, posting_url=j["hostedUrl"], apply_url=j.get("applyUrl") or j["hostedUrl"],
            ))
    elif ats == "ashby":
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            comp = (j.get("compensation") or {}).get("compensationTierSummary")
            jobs.append(Job(
                external_id=j["id"], title=j["title"].strip(),
                location=j.get("location"), department=j.get("department") or j.get("team"),
                employment_type=j.get("employmentType"),
                description_text=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
                compensation=comp, posting_url=j["jobUrl"], apply_url=j.get("applyUrl") or j["jobUrl"],
            ))
    else:
        raise ValueError(ats)
    return jobs
