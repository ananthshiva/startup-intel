"""Company facts from the Bangalore Startup Map for the startups we have a brief for.

One request to the map's homepage (robots.txt allows it; /api/ is disallowed and never
called), which embeds each company's stage, sector, tags, area, location, founders and
founding year. Companies are matched to our briefs by website domain and written to
web/lib/map-profiles.json, which the brief page shows as Reported, linking back to the
company's page on the map.

Usage: python discovery/map_profiles.py [saved-homepage.html]
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import sources  # noqa: E402
from intel.requests import usable_website  # noqa: E402

OUT = ROOT / "web/lib/map-profiles.json"
MAP_URL = "https://www.bangalorestartupmap.com/"

# The page streams its data into the HTML as escaped self.__next_f chunks (Next.js).
# The same reader is in sources.py on the branch that adds the map as a discovery
# source; once that lands, these two helpers can come from there.
RSC_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def _rsc_payload(page: str) -> str:
    return "".join(json.loads(f'"{m}"') for m in RSC_CHUNK.findall(page))


def _json_at(text: str, i: int):
    try:
        return json.JSONDecoder().raw_decode(text, i)[0]
    except ValueError:
        return None


def _bsm_companies(data: str):
    """Each company object embedded in the map's page data, once per map slug
    (company objects have a name, a map slug and a website)."""
    seen = set()
    for m in re.finditer(r'\{"name":', data):
        c = _json_at(data, m.start())
        if not isinstance(c, dict) or "slug" not in c or "website" not in c or c["slug"] in seen:
            continue
        seen.add(c["slug"])
        yield c


def _bsm_value(v):
    """The page writes a missing value as "$undefined"; blank it."""
    return "" if v in (None, "$undefined") else v


BSM_BOILERPLATE_TAGS = {"bengaluru office"}


def profiles(page: str) -> dict[str, dict]:
    """Company facts the map's homepage gives for each startup, keyed by website domain:
    stage, sector, tags, area, location, founders and founding year (whatever it has).
    Where the map lists one website twice, the fuller entry wins. Investors (kind "vc")
    are skipped; listed and acquired companies are kept, since their stage is a fact too."""
    data = _rsc_payload(page) or page
    out: dict[str, dict] = {}
    for c in _bsm_companies(data):
        if c.get("kind") != "startup":
            continue
        site = usable_website(c.get("website") or "")
        if not site:
            continue
        year = str(_bsm_value(c.get("founded_year")) or "").strip()
        tags = [t.strip() for t in c.get("tags") or [] if isinstance(t, str) and t.strip()
                and t.strip().lower() not in BSM_BOILERPLATE_TAGS]
        area = str(_bsm_value(c.get("area")) or "").strip()
        loc = str(_bsm_value(c.get("hsr_location")) or "").strip()
        p = {"map_slug": c["slug"],
             "stage": str(_bsm_value(c.get("stage")) or "").strip(),
             "sector": str(_bsm_value(c.get("sector")) or "").strip(),
             "tags": tags,
             "area": "" if area == "Bengaluru" else area,
             "location": "" if loc in (area, "Bengaluru") else loc,
             "founders": [f.strip() for f in str(_bsm_value(c.get("founders")) or "").split(",") if f.strip()],
             "founded": int(year) if re.fullmatch(r"(19|20)\d\d", year) else None}
        p = {k: v for k, v in p.items() if v}
        filled = lambda x: len(x) + len(x.get("founders", []))  # noqa: E731
        if site not in out or filled(p) > filled(out[site]):
            out[site] = p
    return out


def match(found: dict[str, dict], directory: list[dict]) -> dict[str, dict]:
    """Our brief slug -> the map's facts for the company with the same website."""
    out = {}
    for d in directory:
        p = found.get(usable_website(d["w"]))
        if p:
            out[d["l"]] = p
    return dict(sorted(out.items()))


def main() -> int:
    page = Path(sys.argv[1]).read_text(encoding="utf-8") if len(sys.argv) > 1 else sources.fetch(MAP_URL)
    found = profiles(page)
    if not found:
        print("No companies found on the map's homepage; its page format may have changed. Nothing written.")
        return 1
    directory = json.loads((ROOT / "web/lib/directory.json").read_text(encoding="utf-8"))
    got = match(found, directory)
    OUT.write_text(json.dumps({"source": MAP_URL, "retrieved": dt.date.today().isoformat(),
                               "companies": got}, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8")
    print(f"{len(found)} startups on the map, {len(got)} of them have a brief -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
