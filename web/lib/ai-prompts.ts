// Prompts and answer schemas for AI work done with a visitor's own key. They
// mirror fetchers/intel/profile.py and fetchers/intel/jobmatch.py, with one
// extra rule: values must reuse the source's own words, because results from
// a visitor's key are only accepted when every word of a value is in its quote
// (fetchers/intel/contributions.py). The checker, not the prompt, is what
// keeps results honest, so drift here costs accepted items, never trust.

export const PROFILE_FIELDS: Record<string, string> = {
  what_it_sells: "One or two plain sentences on what the company sells or offers.",
  customers: "Who buys or uses it (for example: small businesses, consumers, banks).",
  products: "Named products or services, one per item.",
  named_customers: "Customer or partner organisations the company names on these pages.",
  founders: "People these pages name as the company's founders or co-founders, one per item, by full name only.",
  founded: "The year the company was founded, only if a page states it (value: just the year).",
  team_size: "Team or employee size, only as a page states it (e.g. '500+ employees').",
  investors: "Investors or backers these pages name, one organisation or person per item.",
  offices: "Cities or countries where the pages say the company has offices.",
};

const ITEM = {
  type: "object",
  properties: {
    value: { type: "string" },
    quote: { type: "string", description: "Exact sentence copied from the page that supports the value." },
    page: { type: "integer", description: "Number of the page the quote is from." },
  },
  required: ["value", "quote", "page"],
};

export const PROFILE_SCHEMA = {
  type: "object",
  properties: Object.fromEntries(Object.keys(PROFILE_FIELDS).map((f) => [f, { type: "array", items: ITEM }])),
  required: Object.keys(PROFILE_FIELDS),
};

export function profilePrompt(company: string, pages: { url: string; text: string }[]): string {
  const docs = pages.map((p, i) => `=== PAGE ${i} (${p.url}) ===\n${p.text}`).join("\n\n");
  const fields = Object.entries(PROFILE_FIELDS).map(([k, v]) => `- ${k}: ${v}`).join("\n");
  return `You extract facts about ${company} from its own web pages, below.

Rules:
- Use only these pages. Do not use outside knowledge.
- For every item, copy an exact supporting quote from the page, character for character.
- Write each value using only words that appear in its quote. Shorten, but don't rephrase.
- If the pages don't support a field, return an empty list for it. Never guess.
- At most 6 items per field (10 for investors).

Fields:
${fields}

${docs}`;
}

const CATEGORIES = ["technical", "tool", "domain", "analytical", "communication", "leadership", "other"];
const QUOTED = { type: "object", properties: { text: { type: "string" }, quote: { type: "string" } }, required: ["text", "quote"] };

export const JOB_SCHEMA = {
  type: "object",
  properties: {
    skills: {
      type: "array",
      items: {
        type: "object",
        properties: {
          name: { type: "string", description: "Short skill name, using the posting's own words (e.g. 'SQL', 'Stakeholder management')." },
          importance: { type: "string", enum: ["required", "preferred"] },
          category: { type: "string", enum: CATEGORIES },
          quote: { type: "string", description: "Exact text copied from the posting that names this skill." },
        },
        required: ["name", "importance", "category", "quote"],
      },
    },
    experience: { type: "array", items: QUOTED, description: "At most one item: years or level of experience asked for." },
    responsibilities: { type: "array", items: QUOTED },
  },
  required: ["skills", "experience", "responsibilities"],
};

export function jobPrompt(title: string, description: string): string {
  return `Extract what the employer asks for in the job posting below.

Rules:
- Use only the posting text. No outside knowledge, no assumptions about the role.
- skills: each distinct skill, tool, language or ability the posting asks for (at most 15).
  Name it in the posting's own words. Mark "preferred" only if the posting says nice-to-have,
  preferred, bonus, plus or similar; otherwise "required".
- experience: the years or level of experience asked for, if stated. Otherwise an empty list.
- responsibilities: up to 6 main things the person will do, as short phrases using only words from their quote.
- Every item needs a quote copied exactly, character for character, from the posting.

=== JOB: ${title} ===
${description.slice(0, 12000)}`;
}
