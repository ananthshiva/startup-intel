// Facts researched by hand from public sources (headlines, articles, company pages), by brief slug.
// Written by fetchers/researched_facts.py from data/researched_facts.csv after the
// same quote check the fetchers use; server-only. Shown as Reported claims next to
// what the fetchers store, so a brief is current even before they next run.
import data from "./researched-facts.json";
import type { Claim } from "./db";

type Fact = {
  field: string;
  value: string;
  source_name: string;
  source_url: string;
  published: string;
  retrieved: string;
  quote: string;
};

const facts = (data as { companies: Record<string, Fact[]> }).companies;

// Six months for funding, one year otherwise, as in fetchers/intel/claims.py.
const staleAfter = (f: Fact) => {
  const d = new Date(f.retrieved);
  d.setMonth(d.getMonth() + (f.field === "funding_round" ? 6 : 12));
  return d.toISOString();
};

export function researchedClaims(slug: string, existing: Claim[] = []): Claim[] {
  // Skip a fact the fetchers already stored from the same page for the same field.
  const seen = new Set(existing.filter((c) => c.sources?.url).map((c) => `${c.field}|${c.sources!.url}`));
  return (facts[slug] ?? [])
    .filter((f) => !seen.has(`${f.field}|${f.source_url}`))
    .map((f) => ({
      field: f.field,
      value: f.value,
      label: "reported",
      quote: f.quote,
      method_note: null,
      extraction_method: "manual",
      stale_after: staleAfter(f),
      created_at: f.retrieved,
      sources: { url: f.source_url, source_name: f.source_name, retrieved_at: f.retrieved, published_at: f.published },
    }));
}
