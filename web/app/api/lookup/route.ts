// Lookup for the browser extension. It receives only a company name, the
// careers site's domain and a role title, never the job text or a resume, and
// returns the short brief and matching roles we already hold. Public data, so
// any origin (the extension's) may read it.

import { getCompany, listCompanies } from "@/lib/db";
import { findCompany, titleScore } from "@/lib/lookup";
import { clientIp, hit } from "@/lib/ratelimit";

export const revalidate = 600;

// s-maxage lets Vercel's CDN answer a repeat of the same lookup for 10 minutes
// without running this function (or counting against the function quota).
const HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Cache-Control": "public, max-age=300, s-maxage=600, stale-while-revalidate=3600",
};
const NO_STORE = { "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store" };
const BRIEF_FIELDS = ["what_it_sells", "customers"];

// The extension looks up once each time its popup opens, so a person stays
// far below this. A script looping over names does not.
const LOOKUP_LIMIT = 30;
const LOOKUP_WINDOW_MS = 60_000;

export async function GET(req: Request) {
  const limit = hit("lookup", clientIp(req.headers), LOOKUP_LIMIT, LOOKUP_WINDOW_MS);
  if (!limit.ok)
    return Response.json(
      { error: "Too many lookups from this address. Please wait a minute and try again." },
      { status: 429, headers: { ...NO_STORE, "Retry-After": String(limit.retryAfter) } },
    );

  const q = new URL(req.url).searchParams;
  const names = q.getAll("company").map((s) => s.slice(0, 120)).filter(Boolean);
  const domain = q.get("domain")?.slice(0, 120) ?? null;
  const title = q.get("title")?.slice(0, 200) ?? "";
  if (!names.length && !domain)
    return Response.json({ error: "Pass company and/or domain." }, { status: 400, headers: NO_STORE });

  try {
    const hit = findCompany(await listCompanies(), names, domain);
    if (!hit) return Response.json({ found: false }, { headers: HEADERS });
    const data = await getCompany(hit.slug);
    if (!data) return Response.json({ found: false }, { headers: HEADERS });

    const base = new URL(req.url).origin;
    const brief = data.claims
      .filter((c) => BRIEF_FIELDS.includes(c.field) && c.label !== "unavailable" && c.value)
      .map((c) => ({
        field: c.field,
        value: c.value,
        label: c.label,
        quote: c.quote,
        source: c.sources ? { name: c.sources.source_name, url: c.sources.url, retrieved_at: c.sources.retrieved_at } : null,
      }));
    const roles = title
      ? data.jobs
          .map((j) => ({ j, score: titleScore(title, j.title) }))
          .filter((r) => r.score >= 0.5)
          .sort((a, b) => b.score - a.score)
          .slice(0, 3)
          .map(({ j, score }) => ({
            title: j.title,
            location: j.location,
            analysed: Boolean(j.job_analyses),
            score: Math.round(score * 100) / 100,
            url: `${base}/c/${data.company.slug}/jobs/${j.id}`,
          }))
      : [];

    return Response.json(
      {
        found: true,
        company: { name: data.company.name, slug: data.company.slug, website: data.company.website },
        brief_url: `${base}/c/${data.company.slug}`,
        brief,
        open_roles: data.jobs.length,
        headlines: data.news.length,
        roles,
      },
      { headers: HEADERS },
    );
  } catch (e) {
    return Response.json({ error: e instanceof Error ? e.message : "Lookup failed" }, { status: 502, headers: NO_STORE });
  }
}
