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
