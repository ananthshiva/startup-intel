# Sources

How the brief for each company is gathered, and where it is going.

## Two services

* **Discovery** finds startups (`discovery/`, plus the ones people add from the browser extension)
  and adds a set number per run (`DISCOVER_COUNT`, default 50) to `data/companies.csv`.
* **Intel** (`fetchers/gather.py`, daily Gather intel workflow) takes one company at a time
  and runs every source below in order, each using what the earlier ones found (the legal
  name and founders from the company's site tell namesakes apart in news articles, for
  example). Each run is stored in `intel_runs` with what every step did and which items the
  brief still lacks. Requests from the extension go first and get a run at once; then
  companies with no full run, then the stalest. The free Gemini tier allows about 10 runs a day.
* The daily sweeps (jobs, news, articles, site facts) keep every company fresh without AI. Every source writes
claims under the rules in [trust-model.md](trust-model.md); a brief shows each fact with
its label and source, and conflicting sources side by side.

## Today

| Source | What it gives | How | Coverage limit |
|---|---|---|---|
| Company site, by rule ([sitefacts.py](../fetchers/intel/sitefacts.py)) | CIN, legal name, schema.org founding date, founders and headcount, profile links | Homepage plus the footer and About pages it links to; no AI | Every company every 30 days |
| Company site, homepage meta description | One line on what it sells | No AI | Every company every 30 days |
| Company site, AI profile ([profile.py](../fetchers/intel/profile.py)) | What it sells, customers, products, founders, investors, team size, offices | Gemini extracts, a code check keeps only quoted values | 15 companies a day (free tier) |
| Public ATS boards ([ats.py](../fetchers/intel/ats.py)) | Open roles | Greenhouse, Lever, Ashby and other public APIs | Companies with a public board |
| Google News RSS ([news.py](../fetchers/intel/news.py)) | Headlines by category | Rules on the headline | All companies every 2 days |
| Full articles ([articles.py](../fetchers/intel/articles.py)) | The article's opening paragraphs naming the company; founding year and founders | Inc42's archive search and YourStory and Inc42 full-text feeds; a name that is also an ordinary word needs the company's website, legal name or a founder in the article; founding year by majority across articles; no AI | Every company every 14 days, feeds daily |
| Funding ([funding.py](../fetchers/intel/funding.py)) | Rounds, amounts, investors | Gemini reads headlines and, where we have it, the article's opening; a code check keeps only values in that text | 10 companies a day |
| Wikidata and Wikipedia | Founded, founders, headcount, investors, listing | Matched by official website only | Few young startups have an item |
| Bangalore Startup Map | Stage, sector, tags, area, founders | One read of its page data | About 750 companies |
| Researched by hand | Funding, listings, founders and more | Headline or page sentence as the quote | A few dozen facts |

## Next

1. **Registry by CIN.** The CIN read from a company's site ties the brand to one MCA entity.
   Look it up in the MCA master data published on the Open Government Data platform for
   status (active, struck off, under liquidation), paid-up capital and registered address.
2. **Web search for profile snippets** (built: `fetchers/intel/websearch.py`; needs search
   grounding on the Gemini key, which the free tier answered with "quota exceeded" in testing). Ask Gemini with Google Search turned on (as
   [findsite.py](../fetchers/intel/findsite.py) does for websites) for a company's team size,
   headquarters, founding year and funding, reading the search snippets of its LinkedIn and
   Crunchbase pages without visiting those sites. A grounded answer is the model's summary of
   search results: we get the URLs it cites, not the snippet text, so the quote check can't run
   against a page we fetched. These facts are therefore Reported, cite the page the answer
   names, and are shown as confirmed only when another source agrees. Searches are capped per
   day, since the free allowance for search grounding is small and changes often.
3. **Pages that need JavaScript.** Load them in a headless browser when the plain fetch
   returns too little text.
4. **Cross-checking.** For each field, count the sources that agree and flag the ones that don't
   (for example a CIN incorporated in 2019 against a site saying founded 2015).
5. **AI only for gaps.** Spend the Gemini free tier on fields no rule-based source filled.
