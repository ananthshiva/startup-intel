// Company details sent by the extension from a LinkedIn company page.

export const FIELDS: Record<string, number> = { founded: 4, team_size: 60, headquarters: 120, industry: 120, specialties: 500, website: 200 };

// The details the extension sent, trimmed to the fields and sizes we take,
// each value inside its quote; or why none can be taken.
export function cleanFacts(raw: unknown): { facts: Record<string, { value: string; quote: string }> } | { error: string } {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return { error: "facts must be an object" };
  const facts: Record<string, { value: string; quote: string }> = {};
  for (const [field, f] of Object.entries(raw as Record<string, unknown>)) {
    if (!(field in FIELDS)) continue;
    const { value, quote } = (f ?? {}) as { value?: unknown; quote?: unknown };
    if (typeof value !== "string" || typeof quote !== "string") continue;
    const v = value.replace(/\s+/g, " ").trim();
    const q = quote.replace(/\s+/g, " ").trim();
    if (!v || v.length > FIELDS[field] || q.length > FIELDS[field] + 40 || !q.includes(v)) continue;
    facts[field] = { value: v, quote: q };
  }
  return Object.keys(facts).length ? { facts } : { error: "No company details to save." };
}
