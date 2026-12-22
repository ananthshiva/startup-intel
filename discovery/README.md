# Discovering lesser-known startups

`expansion/` built the list from public knowledge, which favours well-known names.
`discovery/` adds early-stage and lesser-known Indian startups from sources that
name them directly, then checks each one on its own website.

## Sources

All free and public, and within `docs/trust-model.md` (no LinkedIn, Naukri,
Crunchbase, Tracxn or Wellfound):

| Source | What it gives | Filter |
|---|---|---|
| Y Combinator's directory ([yc-oss/api](https://github.com/yc-oss/api)) | name, website, city, batch, industry, hiring flag | active, located in India, not a nonprofit |
| [Antler portfolio](https://www.antler.co/portfolio) | name, website, sectors | country India |
| [Bangalore Startup Map](https://www.bangalorestartupmap.com/) | name, website, sector, open roles by field (engineering, data & AI, product, design...) | startups only: no investors, listed or acquired companies, or big companies' captive centres (GCCs) |
| Entrackr and Inc42 funding headlines, through Google News RSS ([funding_news.py](funding_news.py)) | name, round and amount; the website is found by trying likely domains and kept only when its homepage names the company and shows it is Indian | pre-seed, seed, angel, pre-Series A, Series A or debt rounds of up to about $20M in the last 6 months; no Series B or later |
| Portfolio pages of early-stage Indian investors: India Quotient, First Cheque, Axilor Ventures, Prime Venture Partners, LetsVenture, Huddle, NSRCEL (IIM Bangalore) | company websites linked by the investor | not tagged acquired, exited or closed |

The Bangalore Startup Map is read with one request to its homepage, which embeds every
company and the count of its open roles (robots.txt allows it; its `/api/` is disallowed
and never called). It gives no job titles or links, so the hiring counts go into the
row's `notes` ("Bangalore Startup Map lists 12 open roles: 5 engineering") and the probe
still finds the company's own careers page. Companies hiring engineers are probed first.

Funding headlines don't link to the startups' websites, so `funding_news.py` guesses them from the
name (agrizy.com, agrizy.in, agrizy.ai, getagrizy.com...) and keeps the first one whose title, site
name or first heading carries the name and whose page shows it is Indian (a .in domain, an Indian
city, ₹, +91 or "Pvt Ltd"). A startup with no such website is left out. The row's notes keep the
headline and its date, and say the website was guessed. The outlets' own sites are never crawled.

A source is a "Reported" claim (the investor or accelerator says it backed the
company). Every row keeps its `source` and `source_url`; a company found by
several sources lists them all.

Tried and left out: Startup India's search API (refuses automated requests; its only public
list is a 2018 PDF with no websites), the MCA company master data on data.gov.in (open, but
millions of companies with no websites, last updated November 2023), Product Hunt (its API
needs permission for commercial use and gives no location), incubator pages that don't link
to their startups' websites (SINE at IIT Bombay, IIT Madras Research Park),
Hacker News "Who is hiring" threads (mostly job seekers and foreign companies
hiring remotely in India), Wikidata (too few small startups, and noisy country data),
and portfolio pages that render their list with JavaScript (Kalaari, Elevation,
Stellaris, 3one4, Titan, Venture Catalysts, Surge).

## Steps

1. `discover.py` collects candidates, merges duplicates across sources and drops
   companies already in `data/startups_india.csv` or `data/companies.csv`
   (same website or same name). Output: `candidates.csv`.
2. `probe.py` visits each candidate's own website with the expansion probe
   (careers page, job board, public Greenhouse/Lever/Ashby API) and also reads the
   homepage's name and city, and notices redirects to another domain and
   parked or spam domains. Output: `results.csv`.
3. `finalize.py` turns away dead or doubtful sites (`rejected.csv`, with the reason),
   applies manual review (`DROP`), and writes the rest into `data/startups_india.csv`
   next to the expansion rows. When a YC company that says it is hiring has no
   board of its own, its YC job board is recorded (`ats = ycombinator`).

Run it with the **Discover startups** workflow (by hand, or by pushing a change to
these scripts on a `claude/**` branch). It commits the CSVs to the branch it ran on.
`expansion/finalize.py` keeps discovery rows when it is re-run, and the other way round.

To add a source: write a parser in `sources.py` that returns rows of
`name, website, city, sector, source, source_url`, add it to `collect()`, and add a test
with a small HTML or JSON sample in `tests/test_discovery.py`.

## On the site

The site lists the companies in `data/companies.csv` (their jobs are synced daily and
their briefs built weekly). `to_site.py` adds every startup in the list whose jobs the
site can sync: a Greenhouse, Lever or Ashby board linked from its own site, or a guessed
board whose postings name the company's domain (`verify_boards.py`, results in
`data/board_checks.csv`). Everything else is written to `web/lib/directory.json` and
shown on the `/startups` page with a link to the company's own careers page.
