"""One-off: fetch candidate discovery sources and print what they look like (for designing parsers)."""
import json, re, urllib.request, urllib.parse
from collections import Counter

UA = "startup-intel/0.1 (open-source research project)"
SOCIAL = re.compile(r"(linkedin|twitter|x\.com|facebook|instagram|youtube|medium|google|apple|github|wa\.me|whatsapp|webflow|wordpress|w3\.org|schema\.org|gstatic|cloudflare|jquery|typekit|fonts|vimeo|hubspot|cdn|bit\.ly|t\.me|crunchbase|tracxn|wellfound|angel\.co|notion|calendly|forms\.gle|amazonaws|framer|wix|squarespace|youtu\.be|spotify|substack|pinterest|threads\.net)", re.I)

def get(u, data=None, ct=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if ct: h["Content-Type"] = ct
    req = urllib.request.Request(u, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, r.read(40_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:3000].decode("utf-8", "replace")
    except Exception as e:
        return None, str(e)

def outbound(html, own):
    doms = Counter()
    for m in re.finditer(r"""href=["'](https?://[^"'\s>]+)""", html):
        h = urllib.parse.urlparse(m.group(1)).netloc.lower().removeprefix("www.")
        if h and own not in h and not SOCIAL.search(h):
            doms[h] += 1
    return doms

PAGES = {
    "indiaquotient": "https://www.indiaquotient.in/portfolio",
    "primevp": "https://www.primevp.in/portfolio",
    "stellaris": "https://stellarisvp.com/portfolio/",
    "3one4": "https://www.3one4capital.com/portfolio",
    "kae": "https://www.kae-capital.com/portfolio",
    "endiya": "https://endiya.com/portfolio/",
    "huddle": "https://www.huddle.work/portfolio",
    "firstcheque": "https://www.firstcheque.vc/portfolio",
    "mumbaiangels": "https://www.mumbaiangels.com/portfolio",
    "chennaiangels": "https://www.thechennaiangels.com/portfolio",
    "nexus": "https://nexusvp.com/portfolio/",
    "piventures": "https://www.piventures.in/portfolio",
    "arkam": "https://www.arkamventures.com/portfolio",
    "javacapital": "https://www.javacapital.in/portfolio",
    "thub": "https://t-hub.co/startups/",
    "intvp": "https://www.ivp.in/portfolio/",
    "riverwalk": "https://riverwalk.vc/portfolio",
    "unicornindia": "https://www.unicornivc.com/portfolio",
    "ideaspring": "https://www.ideaspringcap.com/portfolio",
    "leadangels": "https://www.leadangels.in/portfolio",
    "auxano": "https://www.antler.co/portfolio",
}
for k, u in PAGES.items():
    code, html = get(u)
    d = outbound(html, urllib.parse.urlparse(u).netloc.removeprefix("www.").split(".")[0])
    print(f"\n=== {k} {code} {len(html)} bytes, {len(d)} outbound domains")
    print("   ", " ".join(x for x, _ in d.most_common(60)))
    if k == "auxano":
        i = html.find("aignosis.in"); print("   CARD:", re.sub(r"\s+", " ", html[i-2500:i+1500]))
    if False:
        for m in list(re.finditer(r"India|Bengaluru|Bangalore", html))[:3]:
            print("   SNIP:", re.sub(r"\s+", " ", html[max(0, m.start()-300): m.end()+200]))
    if k == "inc42_feed":
        print("   TITLES:", re.findall(r"<title>(.*?)</title>", html)[:30])
    if len(d) < 5 and code == 200:
        print("   HEAD:", re.sub(r"\s+", " ", html[:600]))

# Wikidata, lighter query
q = """SELECT ?item ?itemLabel ?site (YEAR(?inc) AS ?y) WHERE {
  ?item wdt:P17 wd:Q668; wdt:P452 ?ind; wdt:P856 ?site; wdt:P571 ?inc.
  FILTER(YEAR(?inc) >= 2010)
  FILTER NOT EXISTS { ?item wdt:P576 ?d } FILTER NOT EXISTS { ?item wdt:P414 ?x }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}"""
code, body = get("https://query.wikidata.org/sparql", urllib.parse.urlencode({"query": q, "format": "json"}).encode(), "application/x-www-form-urlencoded")
print("\n=== wikidata", code, len(body))
try:
    rows = json.loads(body)["results"]["bindings"]
    print("   rows", len(rows)); [print("  ", r["itemLabel"]["value"], r["site"]["value"], r.get("y", {}).get("value")) for r in rows[:40]]
except Exception as e:
    print("   ", body[:500])

# YC India
code, body = get("https://yc-oss.github.io/api/companies/all.json")
yc = json.loads(body)
ind = [c for c in yc if "India" in (c.get("regions") or []) or "India" in (c.get("all_locations") or "")]
print("\n=== yc total", len(yc), "india", len(ind), Counter(c.get("status") for c in ind))
print("   keys", list(yc[0].keys()))
print("   sample", json.dumps(ind[0])[:1500])

# HN
code, body = get("https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=40")
st = [(h["objectID"], h["title"]) for h in json.loads(body)["hits"] if "hiring?" in h["title"].lower()]
print("\n=== hn stories", st[:14])
code, body = get(f"https://hn.algolia.com/api/v1/items/{st[0][0]}")
kids = json.loads(body)["children"]
ind = [k for k in kids if k.get("text") and re.search(r"India|Bangalore|Bengaluru|Mumbai|Gurgaon|Pune|Hyderabad", k["text"].split("<p>")[0])]
print("   comments", len(kids), "india-first-line", len(ind))
for k in ind[:15]:
    print("   ", k["text"].split("<p>")[0][:250])
