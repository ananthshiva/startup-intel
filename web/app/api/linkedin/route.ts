// Save from the browser extension on a company's LinkedIn page: the About
// details it read there (founded, company size, headquarters, industry,
// specialties, website) for a company we cover. Nothing is written to the
// brief here. The details wait in page_facts until
// fetchers/process_page_facts.py has checked they belong to that company, and
// then show as Reported claims citing the LinkedIn page. We never fetch
// LinkedIn ourselves.

import { dispatch, filePageFacts, listCompanies } from "@/lib/db";
import { cleanFacts } from "@/lib/page-facts";
import { clientIp, hit as rateLimit } from "@/lib/ratelimit";
import { withTracked } from "@/lib/tracked";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Cache-Control": "no-store",
};
const LINKEDIN = /^https:\/\/www\.linkedin\.com\/company\/[a-z0-9][a-z0-9_.-]{0,99}\/$/;

const fail = (status: number, error: string, extra: Record<string, string> = {}) =>
  Response.json({ error }, { status, headers: { ...CORS, ...extra } });

export function OPTIONS() {
  return new Response(null, { status: 204, headers: CORS });
}

export async function POST(req: Request) {
  const limit = rateLimit("linkedin", clientIp(req.headers), 10, 10 * 60_000);
  if (!limit.ok) return fail(429, "Too many saves from this address. Please wait a few minutes.", { "Retry-After": String(limit.retryAfter) });

  const body = (await req.json().catch(() => null)) as Record<string, unknown> | null;
  if (!body) return fail(400, "Send JSON.");
  const slug = typeof body.company_slug === "string" ? body.company_slug.slice(0, 120) : "";
  const url = typeof body.linkedin_url === "string" ? body.linkedin_url : "";
  const name = typeof body.name === "string" ? body.name.replace(/\s+/g, " ").trim().slice(0, 120) : "";
  if (!LINKEDIN.test(url)) return fail(400, "Not a LinkedIn company page.");
  const cleaned = cleanFacts(body.facts);
  if ("error" in cleaned) return fail(400, cleaned.error);

  try {
    if (!withTracked(await listCompanies()).some((c) => c.slug === slug)) return fail(404, "That company isn't on startup-intel.");
    await filePageFacts({ id: crypto.randomUUID(), company_slug: slug, source_url: url, page_name: name || null, facts: cleaned.facts });
  } catch (e) {
    if (e instanceof Error && e.message.includes("Too many saved pages")) return fail(429, "startup-intel is busy. Please try again later.");
    return fail(502, e instanceof Error ? e.message : "Save failed");
  }
  // The same run that adds requested companies checks saved pages.
  await dispatch("process-requests.yml");
  return Response.json({ queued: true }, { status: 202, headers: CORS });
}
