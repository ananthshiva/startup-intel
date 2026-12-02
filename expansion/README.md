# Startup list expansion (100 → ~600)

`data/startups_india.csv` lists 602 Indian startups (301 in Bengaluru), each with its
website, city, sector, careers page and detected job board. It is a separate file so the
fetchers that read `data/companies.csv` are unaffected. Lesser-known startups found by
[`discovery/`](../discovery/README.md) are added to the same file (their `source` column
names where they were found); `finalize.py` keeps those rows when it is re-run.

How it was built:

1. `candidates.csv`: the 100 seed startups plus ~510 more, chosen from public knowledge of the
   Indian startup ecosystem (no LinkedIn, Crunchbase or Tracxn scraping).
2. `probe_expansion.py` (reuses `coverage/probe_ats.py` unchanged) fetches each company's own
   site, finds its careers page, detects the ATS from links, and confirms Greenhouse, Lever and
   Ashby boards through their public APIs. It runs on GitHub Actions (`expand-list.yml`) and
   writes `results.csv`.
3. `finalize.py` applies manual review: drops 11 companies that shut down or were acquired,
   rejects ATS slug guesses that matched another company, and writes the final file.

`confidence` column:

- **high**: site reachable and a careers page or job board found (or board already in use).
- **medium**: site reachable but no careers page found, or the board was found by guessing its
  slug on a public API (the note says so; check the board is really this company's).
- **uncertain**: the site blocked or did not answer the probe, so the website is unverified.

Re-run: push a change to `expansion/candidates.csv` on a `claude/**` branch (or run the
workflow by hand), pull `results.csv`, then `python expansion/finalize.py`.
