# Trust model

| Label | Meaning | Allowed sources |
|---|---|---|
| Verified | Stated in an official record or by the company itself | MCA registry, regulatory filings, company site or ATS board |
| Reported | Stated by a credible third party, not confirmed by the company | Named news outlets, funding databases, Layoffs.fyi, a company's LinkedIn page as saved by a reader with the extension |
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
8. We never fetch LinkedIn. A company's LinkedIn About details (founded, size, headquarters,
   industry, specialties, website) reach us only when a reader presses Save in the extension on
   that page. They are Reported, not Verified, because we can't re-read the page ourselves: each
   cites the page, is marked `extension:linkedin`, and is kept only if the page's website is the
   company's own domain (or, with no website listed, the names match).
9. All AI work runs on the project's own key. Results made earlier with a visitor's own AI key
   (a feature since removed) passed a stricter quote check and stay marked as run with a
   visitor's key wherever they are shown.
