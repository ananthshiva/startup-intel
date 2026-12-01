"""Company facts from Wikidata, matched only by the company's official website.

Matching on the official-website property (P856) rather than on the name
avoids namesakes. Founders' other companies are included only when the
founder is linked from the company's own Wikidata entry. Wikidata is edited
by volunteers, so everything from it is labelled Reported and links back to
the item so readers can check its references.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

ENDPOINT = "https://query.wikidata.org/sparql"
UA = "startup-intel/0.1 (https://github.com/ananthshiva/startup-intel; open-source research tool)"


def sparql(query: str) -> list[dict]:
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/sparql-results+json"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return [{k: v["value"] for k, v in b.items()} for b in json.loads(r.read())["results"]["bindings"]]
        except Exception:  # noqa: BLE001
            if i == 2:
                raise
            time.sleep(5 * (i + 1))
    return []


def site_variants(website: str) -> list[str]:
    host = website.strip().strip("/").removeprefix("www.")
    out = []
    for scheme in ("https", "http"):
        for h in (host, "www." + host):
            out += [f"<{scheme}://{h}>", f"<{scheme}://{h}/>"]
    return out


def find_item(website: str) -> list[str]:
    rows = sparql(f"""SELECT DISTINCT ?item WHERE {{
      VALUES ?site {{ {' '.join(site_variants(website))} }}
      ?item wdt:P856 ?site .
    }}""")
    return [r["item"].rsplit("/", 1)[1] for r in rows]


def company_facts(qid: str) -> dict:
    q = f"""SELECT ?p ?val ?valLabel ?date WHERE {{
      VALUES ?p {{ wdt:P571 wdt:P112 wdt:P1951 wdt:P414 wdt:P576 wdt:P159 }}
      wd:{qid} ?p ?val .
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}"""
    emp = f"""SELECT ?n ?date WHERE {{
      wd:{qid} p:P1128 ?st . ?st ps:P1128 ?n . OPTIONAL {{ ?st pq:P585 ?date }}
    }} ORDER BY DESC(?date)"""
    label = sparql(f'SELECT ?l WHERE {{ wd:{qid} rdfs:label ?l FILTER(lang(?l)="en") }}')
    facts: dict = {"qid": qid, "label": label[0]["l"] if label else qid, "inception": None, "founders": [],
                   "investors": [], "exchanges": [], "dissolved": None, "hq": None, "employees": None}
    for r in sparql(q):
        p = r["p"].rsplit("/", 1)[1]
        val = r.get("valLabel") or r["val"]
        vid = r["val"].rsplit("/", 1)[1] if r["val"].startswith("http://www.wikidata.org/entity/") else None
        if p == "P571":
            facts["inception"] = r["val"][:4]
        elif p == "P112":
            facts["founders"].append({"name": val, "qid": vid})
        elif p == "P1951":
            facts["investors"].append(val)
        elif p == "P414":
            facts["exchanges"].append(val)
        elif p == "P576":
            facts["dissolved"] = r["val"][:4]
        elif p == "P159":
            facts["hq"] = val
    rows = sparql(emp)
    if rows:
        facts["employees"] = {"n": rows[0]["n"].split(".")[0], "as_of": (rows[0].get("date") or "")[:4] or None}
    return facts


def founder_ventures(founder_qid: str, exclude_qid: str) -> list[dict]:
    """Other organisations this person founded, with what Wikidata records
    about how they ended up (dissolved, owned by someone else, still active)."""
    rows = sparql(f"""SELECT ?org ?orgLabel ?inception ?dissolved ?ownerLabel WHERE {{
      ?org wdt:P112 wd:{founder_qid} .
      FILTER(?org != wd:{exclude_qid})
      OPTIONAL {{ ?org wdt:P571 ?inception }}
      OPTIONAL {{ ?org wdt:P576 ?dissolved }}
      OPTIONAL {{ ?org wdt:P127 ?owner }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}""")
    out: dict[str, dict] = {}
    for r in rows:
        qid = r["org"].rsplit("/", 1)[1]
        v = out.setdefault(qid, {"qid": qid, "name": r.get("orgLabel", qid), "founded": None, "dissolved": None, "owners": []})
        v["founded"] = v["founded"] or (r.get("inception") or "")[:4] or None
        v["dissolved"] = v["dissolved"] or (r.get("dissolved") or "")[:4] or None
        if r.get("ownerLabel") and r["ownerLabel"] not in v["owners"]:
            v["owners"].append(r["ownerLabel"])
    return [v for v in out.values() if not v["name"].startswith("Q")]


def venture_text(founder: str, v: dict) -> str:
    bits = [f"{founder} also founded {v['name']}"]
    if v["founded"]:
        bits.append(f"founded {v['founded']}")
    if v["dissolved"]:
        bits.append(f"dissolved {v['dissolved']}")
    elif v["owners"]:
        bits.append(f"owned by {', '.join(v['owners'])}")
    else:
        bits.append("no outcome recorded")
    return bits[0] + (" (" + "; ".join(bits[1:]) + ")" if len(bits) > 1 else "")


def countries(qid: str) -> set[str]:
    """QIDs of the item's country and of its headquarters' country."""
    rows = sparql(f"""SELECT DISTINCT ?c WHERE {{
      {{ wd:{qid} wdt:P17 ?c }} UNION {{ wd:{qid} wdt:P159 ?h . ?h wdt:P17 ?c }}
    }}""")
    return {r["c"].rsplit("/", 1)[1] for r in rows}
