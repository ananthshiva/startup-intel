"""One-off: fetch candidate discovery sources and save what they return (for designing parsers)."""
import json, os, sys, urllib.request, urllib.parse

UA = "startup-intel/0.1 (open-source research project)"
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)

SPARQL = """SELECT ?item ?itemLabel ?site ?inception WHERE {
  ?item wdt:P31/wdt:P279* wd:Q4830453; wdt:P17 wd:Q668; wdt:P856 ?site; wdt:P571 ?inception.
  FILTER(YEAR(?inception) >= 2010)
  FILTER NOT EXISTS { ?item wdt:P576 ?d }
  FILTER NOT EXISTS { ?item wdt:P414 ?x }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
} LIMIT 3000"""

GETS = {
    "yc_all": "https://yc-oss.github.io/api/companies/all.json",
    "wikidata": "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(SPARQL),
    "hn_hiring_stories": "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=40",
    "hn_india_comments": "https://hn.algolia.com/api/v1/search?query=bangalore&tags=comment&numericFilters=created_at_i>1730000000&hitsPerPage=50",
    "antler_portfolio": "https://www.antler.co/portfolio",
    "x100_portfolio": "https://www.100x.vc/portfolio",
    "surge": "https://www.peakxv.com/surge/",
    "peakxv_companies": "https://www.peakxv.com/companies/",
    "blume": "https://blume.vc/portfolio",
    "accel_atoms": "https://atoms.accel.com/",
    "venturecatalysts": "https://www.venturecatalysts.in/portfolio",
    "axilor": "https://www.axilor.com/portfolio",
    "iannetwork": "https://www.indianangelnetwork.com/portfolio",
    "lets_venture": "https://www.letsventure.com/portfolio",
    "kalaari": "https://www.kalaari.com/portfolio/",
    "chiratae": "https://www.chiratae.com/portfolio/",
    "elevation": "https://elevationcapital.com/portfolio",
    "speciale": "https://www.speciale.vc/portfolio",
    "inflection": "https://www.inflectionpointventures.com/portfolio",
    "titan_capital": "https://www.titancapital.vc/portfolio",
    "better_capital": "https://www.bettercapital.vc/portfolio",
    "whiteboard": "https://whiteboard.vc/portfolio",
    "ksum": "https://startups.startupmission.in/",
    "startupindia_home": "https://www.startupindia.gov.in/content/sih/en/search.html",
    "inc42_funding_feed": "https://inc42.com/buzz/feed/",
    "entrackr_feed": "https://entrackr.com/feed/",
    "techstars_api": "https://www.techstars.com/portfolio",
    "nasscom_10k": "https://10000startups.com/portfolio/",
    "github_awesome": "https://api.github.com/search/repositories?q=indian+startups+list&sort=stars&per_page=10",
}
POSTS = {
    "startupindia_api": ("https://api.startupindia.gov.in/sih/api/noauth/search/profiles",
                          {"query": "", "focusSector": False, "industries": [], "sectors": [], "states": [],
                           "cities": [], "stages": [], "badges": [], "roles": ["Startup"], "page": 0, "sort": {"orders": [{"field": "registeredOn", "direction": "DESC"}]},
                           "dpiitRecogniseUser": True, "internationalUser": False}),
}

summary = {}
for k, u in GETS.items():
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read(8_000_000); code = r.status; ct = r.headers.get("content-type")
    except urllib.error.HTTPError as e:
        body, code, ct = e.read()[:20000], e.code, ""
    except Exception as e:
        body, code, ct = str(e).encode(), None, ""
    open(f"{OUT}/{k}.txt", "wb").write(body)
    summary[k] = [code, ct, len(body)]
    print(k, code, ct, len(body), flush=True)
for k, (u, payload) in POSTS.items():
    req = urllib.request.Request(u, data=json.dumps(payload).encode(), headers={"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read(8_000_000); code = r.status
    except urllib.error.HTTPError as e:
        body, code = e.read()[:20000], e.code
    except Exception as e:
        body, code = str(e).encode(), None
    open(f"{OUT}/{k}.txt", "wb").write(body)
    print(k, code, len(body), flush=True)
