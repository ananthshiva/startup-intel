# startup-intel

Know the startup before you apply. A free, open-source, India-first tool that turns
any startup job link into a sourced company brief and an honest application guide.

## Principles

- **Every fact has a source, a date and a label:** Verified, Reported, Estimate or Unavailable.
- **The AI is never the source.** It only extracts from cited text, and a code check rejects
  any value that does not appear in the quoted source.
- **Application help never invents skills, experience or achievements.** It can reorder,
  reword or emphasise what is already in your resume; anything new is asked as a question.
- **Legal sources only:** public ATS job board APIs, government registries, news RSS and
  companies' own sites. No crawling of LinkedIn, Naukri, Crunchbase, Glassdoor or AmbitionBox. A company's LinkedIn
  About details arrive only when a reader saves the page they have open with the extension.
- **Resumes stay in your browser.**

## Status

Week 1: data coverage test. `coverage/probe_ats.py` checks how many of 100 Bengaluru
startups publish jobs on a public ATS board (Greenhouse, Lever, Ashby and others).
Run it locally with `cd coverage && python probe_ats.py`, or from the Actions tab.

`data/startups_india.csv` lists about 1,000 Indian startups with their website, careers page
and job board: ~600 from public knowledge ([expansion/](expansion/README.md)) and ~400
lesser-known ones found through Y Combinator's directory, Antler and early-stage fund
portfolios ([discovery/](discovery/README.md)).

Every one of them has a company brief on the site, whether or not we can read its jobs.
`discovery/to_site.py` puts them all in `data/companies.csv` (with a job board only where
we can sync it). A daily Vercel Cron ([web/app/api/cron/daily](web/app/api/cron/daily/route.ts)) starts the fetchers on GitHub Actions, since GitHub never ran this repository's own schedules. They work through them stalest first within small time
budgets, recorded in the `refresh_log` table, so they fit GitHub Actions' and Gemini's free
tiers: news, Wikidata and Wikipedia, each homepage's own description and the facts a site states about itself
(its CIN and legal name, schema.org data and profile links) need no AI; the
fuller AI profile and funding rounds take about 15 and 10 Gemini calls a day.

Some facts are also researched by hand from public sources: `data/researched_facts.csv` lists each with its
source, date and the source's own words as its quote (a headline, or a sentence from an article or the company's
site). It covers funding, listing and status, and the founding year, founders, investors, team size, what the
company sells and its customers. `python fetchers/researched_facts.py` runs them through the
same quote check as the fetchers and writes `web/lib/researched-facts.json`, which the brief pages show as Reported
next to what the fetchers store.

All AI work runs in these fetchers on the project's own key; visitors never need one.

## Planned stack

| Layer | Choice |
|---|---|
| Web app | Next.js on a free host |
| Fetchers | Python, scheduled by GitHub Actions |
| Database | Postgres (Supabase free tier) |
| AI extraction | A free Gemini or Groq API tier, cached briefs |
| Browser extension | Manifest V3, reads only the job or LinkedIn company page you have open, when you click it ([extension/](extension/README.md)) |

See [docs/trust-model.md](docs/trust-model.md) for the labelling rules and [docs/sources.md](docs/sources.md)
for every source, what it gives and what comes next.

## Licence

Code: MIT. Dataset (when published): CC BY 4.0.
