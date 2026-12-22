import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "discovery"))
import map_profiles  # noqa: E402


def _page(companies: list[dict]) -> str:
    """The map homepage's shape: data streamed as escaped self.__next_f chunks, split mid-object."""
    payload = '9:["$","div",null,{"initial":' + json.dumps({"companies": companies, "roles": {}}) + "}]\n"
    half = len(payload) // 2
    return "<html><body>" + "".join(
        f"<script>self.__next_f.push([1,{json.dumps(c)}])</script>" for c in (payload[:half], payload[half:])
    ) + "</body></html>"


def co(**k):
    return {"name": "X", "slug": "x", "kind": "startup", "stage": "$undefined", "sector": "AI", "tags": [],
            "area": "HSR Layout", "hsr_location": "HSR Layout", "website": "https://x.com", "founders": "",
            "founded_year": "$undefined", **k}


def test_profiles_keep_what_the_map_lists():
    got = map_profiles.profiles(_page([
        co(name="Hypergro", slug="hypergro", stage="Seed", tags=["martech", "AI video"], hsr_location="HSR Sector 2",
           website="https://www.hypergro.ai", founders="Rituraj Biswas, Neha Soman", founded_year=2022),
        co(name="Chargebee", slug="chargebee", sector="SaaS", tags=["SaaS", "Bengaluru office"], area="Marathahalli",
           hsr_location="Marathahalli", website="https://chargebee.com", founded_year="2011"),
        co(name="Accel", slug="accel", kind="vc", website="https://accel.com", founders="Someone"),
        co(name="No Site", slug="no-site", website=""),
    ]))
    assert got["hypergro.ai"] == {
        "map_slug": "hypergro", "stage": "Seed", "sector": "AI", "tags": ["martech", "AI video"],
        "area": "HSR Layout", "location": "HSR Sector 2", "founders": ["Rituraj Biswas", "Neha Soman"],
        "founded": 2022}
    # Boilerplate tag dropped, a location equal to the area left out, a year given as text read as a number.
    assert got["chargebee.com"] == {"map_slug": "chargebee", "sector": "SaaS", "tags": ["SaaS"],
                                    "area": "Marathahalli", "founded": 2011}
    assert set(got) == {"hypergro.ai", "chargebee.com"}


def test_a_website_listed_twice_keeps_the_fuller_entry():
    got = map_profiles.profiles(_page([
        co(name="Galaxeye", slug="galaxeye", website="https://galaxeye.space", area="Bengaluru", hsr_location="Bengaluru"),
        co(name="GalaxEye Space", slug="galaxeye-space", website="https://galaxeye.space", area="Whitefield",
           founders="Suyash Singh"),
    ]))
    assert got["galaxeye.space"]["map_slug"] == "galaxeye-space"


def test_matched_to_briefs_by_website():
    found = {"chargebee.com": {"map_slug": "chargebee"}, "hypergro.ai": {"map_slug": "hypergro"}}
    directory = [{"l": "chargebee", "w": "www.chargebee.com"}, {"l": "hypergro-ai", "w": "hypergro.ai"},
                 {"l": "other", "w": "other.in"}]
    assert list(map_profiles.match(found, directory)) == ["chargebee", "hypergro-ai"]


def test_a_listing_that_mixes_two_companies_is_left_out():
    found = {"gokenko.com": {"map_slug": "kenko", "sector": "Healthtech"}}
    directory = [{"l": "kenko", "w": "gokenko.com"}]
    assert map_profiles.match(found, directory) == {}
    assert "kenko" not in json.loads(map_profiles.OUT.read_text(encoding="utf-8"))["companies"]
