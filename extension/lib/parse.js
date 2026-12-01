// Turns what extract.js read from the page into a role, a company and the
// skills the posting asks for. Runs inside the extension; nothing here sends
// anything anywhere. Every skill keeps the line of the posting it came from,
// so the reader can check it, as on the site.

import { SKILLS } from "./skills.js";

const clean = (s) => String(s || "").replace(/\s+/g, " ").trim();

// Hosts of job boards that put the company in the path or subdomain, so the
// domain itself says nothing about the company.
const ATS = [
  [/^(jobs\.lever\.co|boards\.greenhouse\.io|job-boards\.greenhouse\.io|jobs\.ashbyhq\.com|apply\.workable\.com|jobs\.smartrecruiters\.com)$/, "path"],
  [/\.(keka\.com|darwinbox\.in|freshteam\.com|zohorecruit\.(in|com)|recruitee\.com|breezy\.hr|bamboohr\.com|myworkdayjobs\.com|teamtailor\.com|hire\.trakstar\.com)$/, "sub"],
];
const JOB_SITES = /(^|\.)(linkedin\.com|naukri\.com|indeed\.(com|co\.in)|glassdoor\.(com|co\.in)|instahyre\.com|wellfound\.com|angel\.co|cutshort\.io|iimjobs\.com|hirist\.(com|tech)|foundit\.in|google\.com)$/;

const tidyToken = (t) => clean(decodeURIComponent(t).replace(/[-_]+/g, " ").replace(/\b(careers?|jobs?)\b/gi, ""));

// Company name candidates and a domain from the URL alone.
export function fromUrl(url) {
  let u;
  try {
    u = new URL(url);
  } catch {
    return { names: [], domain: null, kind: "page" };
  }
  const host = u.hostname.replace(/^www\./, "");
  for (const [re, where] of ATS)
    if (re.test(host)) {
      const tok = where === "path" ? u.pathname.split("/").filter(Boolean)[0] : host.split(".")[0];
      return { names: tok ? [tidyToken(tok)] : [], domain: null, kind: "ats" };
    }
  if (JOB_SITES.test(host)) return { names: [], domain: null, kind: "jobsite" };
  // careers.acme.com, acme.com/careers, jobs.acme.in -> "acme"
  const parts = host.split(".");
  const n = /^(co|com|net|org)$/.test(parts[parts.length - 2] ?? "") && parts.length > 2 ? 3 : 2;
  const domain = parts.slice(-n).join(".");
  return { names: [tidyToken(parts[parts.length - n])], domain, kind: "careers" };
}

// "Backend Engineer at Acme" / "Acme - Backend Engineer | Careers" -> pieces.
function splitTitle(t) {
  return clean(t)
    .split(/\s+(?:at|@|\||-|–|—|·|:)\s+/i)
    .map(clean)
    .filter((p) => p && !/^(careers?|jobs?|job openings?|apply|home|linkedin|naukri(\.com)?)$/i.test(p));
}

export function interpret(raw) {
  const url = fromUrl(raw.url);
  const site = raw.site || {};
  const ld = raw.jsonld || {};
  const g = raw.generic || {};
  const source = site.name === "linkedin" ? "LinkedIn" : site.name === "naukri" ? "Naukri" : url.kind === "ats" ? "Job board" : "Careers page";

  const title = clean(site.title || ld.title || g.h1 || splitTitle(g.ogTitle || g.docTitle)[0] || "");
  const names = [site.company, ld.company];
  // LinkedIn and Naukri tab titles read "Role | Company | LinkedIn" and "Role - Company - 2 to 4 years - City".
  if (site.name && !site.company) {
    const parts = splitTitle(String(g.docTitle || "").replace(/^\(\d+\)\s*/, ""));
    if (parts.length >= 2 && parts[0].toLowerCase() === title.toLowerCase()) names.push(parts[1]);
  }
  if (url.kind !== "jobsite") {
    names.push(...url.names, g.ogSite);
    // A title piece that is not the role is usually the company.
    for (const p of splitTitle(g.docTitle || g.ogTitle)) if (p.toLowerCase() !== title.toLowerCase()) names.push(p.replace(/\s+(careers?|jobs?)$/i, ""));
  }
  // De-duplicate ignoring case, keeping the capitalised spelling ("Kitekart" over "kitekart").
  const seen = new Map();
  for (const n of names.map(clean).filter((n) => n && n.length <= 80)) {
    const k = n.toLowerCase();
    if (!seen.has(k) || (seen.get(k) === k && n !== k)) seen.set(k, n);
  }
  const companies = [...seen.values()];
  let domain = url.domain;
  if (!domain && ld.companyUrl) domain = fromUrl(ld.companyUrl).domain;

  // On LinkedIn and Naukri the rest of the page is other jobs and ads, so
  // never fall back to it: skills from there would not be this posting's.
  const description = String(site.description || ld.description || (url.kind === "jobsite" ? "" : g.text) || "").trim();
  const listed = [site.skills, ld.skills].filter(Boolean).join(", ");
  const isJob = Boolean(raw.jsonld || (site.title && site.description) || /\b(responsibilit|requirement|qualification|what you('|’)ll do|about the role|job description)/i.test(description));

  return { url: raw.url, source, title, company: companies[0] || "", companies, domain, description, listed, isJob };
}

// ---- Skills ---------------------------------------------------------------

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const wordRe = (w) => new RegExp(`(^|[^A-Za-z0-9+#])${esc(w)}(s)?(?=$|[^A-Za-z0-9+#])`, w.length <= 3 && w === w.toUpperCase() ? "" : "i");

const PREFERRED_HEAD = /\b(nice to have|good to have|preferred|bonus|plus points?|added advantage|desirable|optional)\b/i;
const REQUIRED_HEAD = /\b(requirements?|qualifications?|must have|you (have|bring|will need)|what we('|’)re looking for|who you are|skills|eligibility|about you)\b/i;
const OTHER_HEAD = /\b(responsibilit|what you('|’)ll do|the role|about (us|the company)|benefits|perks|why join|what we offer|role overview)\b/i;
const PREFERRED_LINE = /\b(is a plus|are a plus|preferred|nice to have|good to have|bonus|advantage|desirable|ideally|optional|optionally)\b/i;
// "A strong background in PHP and Java, with optional experience in Golang":
// only the clause that says optional makes its skills optional.
const clauses = (line) => line.split(/[,;]|\s(?=(?:with|but|and ideally|plus)\s)/i);
const RESP_HEAD = /\b(responsibilit|what you('|’)ll do|what you will do|your role|the role|day to day|key result areas|kras?)\b/i;

const isHeading = (line) => line.length < 70 && !/[.;]$/.test(line) && !/^[•\-*·▪◦●]/.test(line);
const lines = (text) => String(text).split(/\n+/).map(clean).filter(Boolean);

// Short single words ("Go", "R", "TS", "Ops", "ML") only count in their exact case.
const strict = (w) => w.length <= 3 || ["Go", "Spring", "Rust", "Swift", "Ops", "Sales", "Writing", "Hiring", "Retail", "Security", "Testing", "Gaming", "Strategy", "Reporting", "Metrics", "Leadership", "Ownership", "Excel", "Operations", "Branding", "Embedded", "Lending", "Banking", "Retail"].includes(w);
const matcher = (w) => (strict(w) ? new RegExp(`(^|[^A-Za-z0-9+#])${esc(w)}(?=$|[^A-Za-z0-9+#])`) : wordRe(w));

// One- and two-letter names that are also ordinary words need list context:
// "Python, Go and Rust" counts, "Go above and beyond" does not.
const LISTED = "(?=\\s*[,/)]|\\s+(and|or)\\s+[A-Z])";
const CUSTOM = {
  Go: [new RegExp(`(^|[\\s(,/])Go${LISTED}`), /\bGolang\b/i],
  R: [new RegExp(`(^|[\\s(,/])R(${LISTED.slice(3, -1)}|(?=\\s+programming))`)],
};

const DICT = Object.entries(SKILLS).flatMap(([category, entries]) =>
  entries.map(([name, ...alts]) => ({ name, category, res: CUSTOM[name] ?? [name, ...alts].map(matcher) })),
);

export function extractSkills(description, listed = "") {
  const out = new Map();
  let section = "other";
  for (const line of lines(description)) {
    if (isHeading(line)) {
      if (PREFERRED_HEAD.test(line)) section = "preferred";
      else if (REQUIRED_HEAD.test(line)) section = "required";
      else if (OTHER_HEAD.test(line)) section = "other";
    }
    const parts = clauses(line);
    const wholeLine = section === "preferred" || PREFERRED_LINE.test(parts[0]);
    for (const s of DICT) {
      if (!s.res.some((re) => re.test(line))) continue;
      const own = parts.filter((c) => s.res.some((re) => re.test(c)));
      const importance = wholeLine || (own.length > 0 && own.every((c) => PREFERRED_LINE.test(c))) ? "preferred" : "required";
      const prev = out.get(s.name);
      // Keep the strongest reason: a requirements line beats a "nice to have" or a description line.
      if (!prev || (prev.importance === "preferred" && importance === "required"))
        out.set(s.name, { name: s.name, category: s.category, importance, quote: line.slice(0, 280) });
    }
  }
  // Skills the poster tagged (Naukri "Key skills", schema.org skills) count as asked for.
  for (const tag of String(listed).split(/[,|]/).map(clean).filter((t) => t && t.length < 50)) {
    const known = DICT.find((s) => s.res.some((re) => re.test(tag)));
    const name = known ? known.name : tag;
    if (!out.has(name)) out.set(name, { name, category: known ? known.category : "other", importance: "required", quote: `Key skills: ${tag}` });
  }
  const order = { required: 0, preferred: 1 };
  return [...out.values()].sort((a, b) => order[a.importance] - order[b.importance]);
}

export function extractResponsibilities(description, max = 4) {
  const out = [];
  let inside = false;
  for (const line of lines(description)) {
    if (isHeading(line)) {
      inside = RESP_HEAD.test(line);
      continue;
    }
    if (inside && line.length > 15) out.push(line.replace(/^[•\-*·▪◦●]\s*/, ""));
    if (out.length >= max) break;
  }
  return out;
}

export function experience(description) {
  const m = String(description).match(/[^\n.]*\b(\d{1,2})\s*(\+|-|–|to)?\s*(\d{1,2})?\+?\s*(years?|yrs?)\b[^\n.]*/i);
  return m ? clean(m[0]).slice(0, 200) : null;
}

// ---- Advice (same templates as the site's role page) ----------------------

const list = (xs, joiner = "or") => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} ${joiner} ${xs[xs.length - 1]}`);
const names = (skills, cats, importance, max = 5) =>
  skills.filter((s) => cats.includes(s.category) && (!importance || s.importance === importance)).slice(0, max).map((s) => s.name);

export function highlights(skills, responsibilities) {
  const out = [];
  const tech = names(skills, ["technical", "tool"], "required");
  if (tech.length) out.push(`Work or projects where you used ${list(tech)}, if you have them.`);
  if (skills.some((s) => s.category === "analytical")) out.push("Examples where your analysis informed a decision or changed a process.");
  const people = names(skills, ["communication", "leadership"]);
  if (people.length) out.push(`Times you showed ${list(people, "and").toLowerCase()}, with who was involved.`);
  const domain = names(skills, ["domain"]);
  if (domain.length) out.push(`Any experience related to ${list(domain)}.`);
  const resp = responsibilities.slice(0, 2).map((r) => r.replace(/\.$/, "").replace(/^\w/, (c) => c.toLowerCase()));
  if (resp.length) out.push(`Past work similar to what the role involves: ${list(resp, "and")}.`);
  out.push("Measurable results from past work, only where you can back them up.");
  return out;
}

// ---- Resume match (same rule as the site: every meaningful word present) ---

const STOP = new Set(["and", "or", "of", "the", "in", "to", "with", "for", "a", "an", "skills", "skill", "experience", "knowledge",
  "strong", "good", "excellent", "ability", "proficiency", "understanding", "programming", "tools", "concepts", "fundamentals",
  "working", "hands-on", "basic", "advanced"]);
const norm = (s) => s.toLowerCase().replace(/[‘’]/g, "'").replace(/\s+/g, " ");
const skillWords = (name) =>
  (norm(name).match(/[a-z0-9+#.]+/g) ?? []).map((w) => w.replace(/^\.+|\.+$/g, "")).filter((w) => w && !STOP.has(w) && (w.length > 1 || w === "c" || w === "r"));
const hasWord = (text, w) => new RegExp(`(^|[^a-z0-9+#])${esc(w)}(s|es)?([^a-z0-9+#]|$)`).test(text);

export function matchSkill(skill, resumeText) {
  const entry = DICT.find((d) => d.name === skill.name);
  const resumeLines = String(resumeText).split(/\n+/);
  // Known skills also accept their other spellings ("Postgres" for PostgreSQL).
  const tests = entry ? entry.res : [];
  for (const line of resumeLines) {
    const l = norm(line);
    const byWords = skillWords(skill.name).length > 0 && skillWords(skill.name).every((w) => hasWord(l, w));
    if (byWords || tests.some((re) => re.test(line))) return { found: true, line: clean(line).slice(0, 200) };
  }
  return { found: false, line: null };
}
