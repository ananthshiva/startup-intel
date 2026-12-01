// Lookup for the browser extension. It receives only a company name, the
// careers site's domain and a role title, never the job text or a resume, and
// returns the short brief and matching roles we already hold. Public data, so
// any origin (the extension's) may read it.

import { getCompany, listCompanies } from "@/lib/db";
import { findCompany, titleScore } from "@/lib/lookup";

export const revalidate = 600;

const HEADERS = { "Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=300" };
const BRIEF_FIELDS = ["what_it_sells", "customers"];

export async function GET(req: Request) {
  const q = new URL(req.url).searchParams;
  const names = q.getAll("company").map((s) => s.slice(0, 120)).filter(Boolean);
  const domain = q.get("domain")?.slice(0, 120) ?? null;
  const title = q.get("title")?.slice(0, 200) ?? "";
  if (!names.length && !domain)
    return Response.json({ error: "Pass company and/or domain." }, { status: 400, headers: HEADERS });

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
    return Response.json({ error: e instanceof Error ? e.message : "Lookup failed" }, { status: 502, headers: HEADERS });
  }
}
