# Trust model

| Label | Meaning | Allowed sources |
|---|---|---|
| Verified | Stated in an official record or by the company itself | MCA registry, regulatory filings, company site or ATS board |
| Reported | Stated by a credible third party, not confirmed by the company | Named news outlets, funding databases, Layoffs.fyi |
| Estimate | Derived from other data, with the method shown | Our own calculations |
| Unavailable | Searched and not found | None |

## Rules

1. Every fact is stored as a claim: subject, field, value, label, source URL, source name,
   published date, retrieved date, extraction method and a quote of the source text.
2. The value shown must appear in the quoted source text, or the claim is rejected.
3. Conflicting sources are shown side by side with dates, never averaged.
4. Freshness limits: funding and headcount go stale after 6 months, open jobs after 7 days.
5. Founder links to past companies need two matching identifiers (for example name plus DIN).
6. Every card has "Report an error"; the correction log is public.
7. Resume suggestions may only reorder, reword or emphasise what the user already has.
8. AI results made with a visitor's own AI key, from Anthropic, OpenAI or Google (see [/ai-key](../web/app/ai-key/page.tsx)) are
   checked by `fetchers/accept_contributions.py` against sources it fetches itself, never text
   the visitor sends, and must pass a stricter rule: every meaningful word of a value must be
   in its quote. They are marked as run with a visitor's key wherever they are shown.
