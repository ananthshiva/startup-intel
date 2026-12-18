// Turns what extract.js read from the page into a role title and company
// name candidates. Runs inside the extension; nothing here sends anything.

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

  // Only a careers page or company job board URL helps find the company;
  // a LinkedIn or Naukri link is never sent.
  const postingUrl = url.kind === "jobsite" ? null : raw.url;

  return { url: raw.url, postingUrl, kind: url.kind, source, title, company: companies[0] || "", companies, domain };
}

// ---- LinkedIn company pages ------------------------------------------------
// The About details a company publishes on its own LinkedIn page, turned into
// facts that startup-intel stores as Reported, with the page as their source.
// Each fact keeps the page's own words as its quote ("Founded: 2014").

// LinkedIn's label (in English) -> our field. "Industries" is the newer spelling.
const ABOUT_FIELDS = {
  website: "website",
  industry: "industry",
  industries: "industry",
  "company size": "team_size",
  headquarters: "headquarters",
  founded: "founded",
  specialties: "specialties",
};

// https://in.linkedin.com/company/acme/about/?trk=x -> https://www.linkedin.com/company/acme/
export function linkedinCompanyUrl(url) {
  try {
    const u = new URL(url);
    if (!/(^|\.)linkedin\.com$/.test(u.hostname)) return null;
    const m = u.pathname.match(/^\/company\/([^/?#]+)/);
    if (!m) return null;
    const slug = decodeURIComponent(m[1]).toLowerCase();
    return /^[a-z0-9][a-z0-9_.-]{0,99}$/.test(slug) ? `https://www.linkedin.com/company/${slug}/` : null;
  } catch {
    return null;
  }
}

function factValue(field, values) {
  const v = values.map(clean).filter(Boolean);
  if (field === "team_size") return v.find((x) => /\bemployees?\b/i.test(x) && /\d/.test(x)) || null;
  const x = v[0];
  if (!x) return null;
  if (field === "founded") return /^(1[89]\d\d|20\d\d)$/.test(x) ? x : null;
  if (field === "website") {
    try {
      const u = new URL(/^https?:\/\//i.test(x) ? x : `https://${x}`);
      if (!u.hostname.includes(".") || /(^|\.)linkedin\.com$/.test(u.hostname)) return null;
      return x.length <= 200 ? x : null;
    } catch {
      return null;
    }
  }
  return x.length <= (field === "specialties" ? 500 : 120) ? x : null;
}

export function interpretCompanyPage(raw) {
  const page = raw.companyPage;
  const linkedinUrl = linkedinCompanyUrl(raw.url);
  if (!page || !linkedinUrl) return null;
  const facts = {};
  for (const [label, values] of page.about || []) {
    const field = ABOUT_FIELDS[clean(label).toLowerCase()];
    if (!field || facts[field]) continue;
    const value = factValue(field, values);
    if (value) facts[field] = { value, quote: `${clean(label)}: ${clean(values.find((x) => clean(x).includes(value)) ?? value)}` };
  }
  const name = clean(page.name || page.org?.name || "");
  const domain = facts.website ? fromUrl(/^https?:/i.test(facts.website.value) ? facts.website.value : `https://${facts.website.value}`).domain : null;
  return { name, linkedinUrl, facts, domain };
}
