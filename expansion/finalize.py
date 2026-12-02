"""Turn expansion/results.csv into data/startups_india.csv.

Applies manual review on top of the probe:
  * drops companies known to have shut down or been absorbed,
  * rejects ATS slug guesses whose board belongs to a different company,
  * fixes cities for the 100 seed startups (all were listed as Bengaluru),
  * explains why each uncertain row is uncertain.
"""

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Shut down, collapsed or absorbed into another company (public reporting).
DROP = {
    "Koo": "shut down in 2024",
    "BluSmart": "operations halted in 2025",
    "Toppr": "absorbed into BYJU'S",
    "Otipy": "shut down in 2024",
    "CloudCherry": "acquired by Cisco",
    "Recko": "acquired by Stripe; careers redirect to Stripe",
    "Avail Finance": "acquired by Ola Financial",
    "Lido Learning": "shut down in 2022",
    "Milkbasket": "acquired by Reliance",
    "Toplyne": "site returns 404; reported shut down",
    "Dunzo": "operations largely wound down in 2025",
}

# Slug guesses that matched another company's board (checked by board name / jobs).
BAD_GUESS = {"ElasticRun", "KNOT", "Pronto", "Bluestone", "Hopscotch", "River", "Superset",
             "Public", "Kiwi", "Super.money", "Eko", "Bureau", "Ema",
             "Bounce", "Zolo", "Slice"}

SEED_CITY = {
    "Zepto": "Mumbai", "Meesho": "Bengaluru", "Udaan": "Bengaluru", "Licious": "Bengaluru",
    "Freshworks": "Chennai", "Chargebee": "Chennai", "Postman": "Bengaluru", "BrowserStack": "Mumbai",
    "M2P Fintech": "Chennai", "Fampay": "Bengaluru", "Uniphore": "Chennai", "Exotel": "Bengaluru",
    "Plivo": "Bengaluru", "WebEngage": "Mumbai", "CleverTap": "Mumbai", "Gupshup": "Mumbai",
    "Haptik": "Mumbai", "Scaler": "Bengaluru", "upGrad": "Mumbai", "Classplus": "Delhi NCR",
    "Simplilearn": "Bengaluru", "Pristyn Care": "Delhi NCR", "Innovaccer": "Delhi NCR",
    "Country Delight": "Delhi NCR", "Stanza Living": "Delhi NCR", "Urban Company": "Delhi NCR",
    "Kuku FM": "Mumbai", "Dailyhunt": "Bengaluru", "Games24x7": "Mumbai",
    "Mobile Premier League": "Bengaluru", "Dream11": "Mumbai", "Acko": "Mumbai",
    "Digit Insurance": "Pune", "Ripple Insurance": "Bengaluru", "Lendingkart": "Ahmedabad",
    "Fibe": "Pune", "InCred": "Mumbai", "Pine Labs": "Delhi NCR", "Shiprocket": "Delhi NCR",
    "Sprinklr": "Delhi NCR", "Leena AI": "Delhi NCR", "Observe.AI": "Bengaluru",
    "Darwinbox": "Hyderabad", "Juspay": "Bengaluru", "Ola Electric": "Bengaluru",
}

FIELDS = ["name", "website", "city", "sector", "careers_url", "ats", "slug", "board_url",
          "api_confirmed", "open_jobs", "bengaluru_jobs", "schema_jobposting", "confidence",
          "source", "source_url", "notes"]


def clean_url(u):
    return re.sub(r":443(?=/|$)", "", u or "")


def main():
    known = {r["website"]: r for r in csv.DictReader(open(ROOT / "data/companies.csv", encoding="utf-8"))}
    seed = {r["name"] for r in csv.DictReader(open(ROOT / "coverage/companies.csv", encoding="utf-8"))}
    rows, dropped = [], []
    for r in csv.DictReader(open(ROOT / "expansion/results.csv", encoding="utf-8")):
        name = r["name"]
        if name in DROP:
            dropped.append((name, DROP[name]))
            continue
        if name in BAD_GUESS and r["notes"].startswith("slug guess"):
            for k in ("ats", "slug", "board_url", "api_confirmed", "open_jobs", "bengaluru_jobs"):
                r[k] = ""
            if r["careers_url"].startswith(("https://job-boards.greenhouse", "https://jobs.ashbyhq", "https://jobs.lever")):
                r["careers_url"] = ""
            r["notes"] = "slug guess rejected (board belongs to another company)"
            r["confidence"] = "medium" if r["reachable"] else "uncertain"
        if name in seed:
            r["city"] = SEED_CITY.get(name, "Bengaluru")
        k = known.get(r["website"])
        if k and k["ats"]:  # board already confirmed and in use by the job fetcher
            if (r["ats"], r["slug"]) != (k["ats"], k["board"]):
                r["ats"], r["slug"], r["open_jobs"], r["bengaluru_jobs"] = k["ats"], k["board"], "", ""
            r["api_confirmed"], r["confidence"] = "yes", "high"
            r["board_url"] = {"greenhouse": "https://job-boards.greenhouse.io/{}", "lever": "https://jobs.lever.co/{}",
                              "ashby": "https://jobs.ashbyhq.com/{}"}[k["ats"]].format(k["board"])
            r["careers_url"] = r["careers_url"] or r["board_url"]
            r["notes"] = "board in data/companies.csv (used by the job fetcher)"
        r["careers_url"] = clean_url(r["careers_url"])
        if r["confidence"] == "uncertain" and "not reachable" in r["notes"]:
            code = r["notes"].split("HTTP ")[-1].rstrip(")")
            r["notes"] = ("site blocks automated checks (HTTP 403/429); website from public knowledge, not verified"
                          if code in ("403", "429", "405") else
                          f"website did not respond to the probe (HTTP {code}); check by hand")
        if r["notes"].startswith("slug guess;"):
            r["notes"] += "; check the board is this company's"
        r["source"] = "seed list" if name in seed else "public knowledge; website checked by probe"
        rows.append({k: r.get(k, "") for k in FIELDS})

    out = ROOT / "data/startups_india.csv"
    # Keep the rows added by discovery/finalize.py (they have their own source).
    sources = {"seed list", "public knowledge; website checked by probe"}
    rows += [{k: r.get(k, "") for k in FIELDS} for r in csv.DictReader(open(out, encoding="utf-8"))
             if r["source"] not in sources]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {out}; dropped {len(dropped)}: {dropped}")


if __name__ == "__main__":
    main()
