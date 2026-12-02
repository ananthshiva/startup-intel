import re, sys
sys.path.insert(0, "discovery")
import sources
for fund, dom in [("India Quotient", "saveo.in"), ("India Quotient", "convin.ai"), ("First Cheque", "refrens.com"), ("First Cheque", "zipy.ai"),
                  ("Axilor Ventures", "locofast.com"), ("Prime Venture Partners", "recko.io"), ("Huddle", "boldcare.in"), ("LetsVenture", "zypp.app")]:
    h = sources.fetch(sources.PORTFOLIOS[fund])
    i = h.find(dom)
    print(f"\n===== {fund} {dom}\n", re.sub(r"\s+", " ", h[i-1800:i+1200]))
h = sources.fetch(sources.PORTFOLIOS["First Cheque"])
print("\nFC acquired mentions:", len(re.findall("Acquired", h)), "exited:", len(re.findall("Exited", h)))
for m in list(re.finditer(r"(?i)acquired|exited", h))[:6]:
    print("   ", re.sub(r"\s+", " ", h[m.start()-300:m.end()+100]))
