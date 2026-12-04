// Receives the answer a visitor's browser got from Claude, GPT or Gemini with
// the visitor's own key (never the key itself) and queues it. Nothing is published here:
// fetchers/accept_contributions.py checks every item against sources it
// fetches itself, then writes what passes. GET reports a result's status.

import { revalidatePath } from "next/cache";
import { fileContribution, getContribution } from "@/lib/db";
import { clientIp, hit as rateLimit } from "@/lib/ratelimit";

const MAX_BYTES = 100_000;

export async function POST(req: Request) {
  const limit = rateLimit("ai-contribute", clientIp(req.headers), 20, 10 * 60_000);
  if (!limit.ok)
    return Response.json(
      { error: "Too many results from this address. Please wait a few minutes." },
      { status: 429, headers: { "Cache-Control": "no-store", "Retry-After": String(limit.retryAfter) } },
    );
  const raw = await req.text();
  if (raw.length > MAX_BYTES) return Response.json({ error: "Result too large." }, { status: 413 });
  let body: { kind?: unknown; slug?: unknown; job_id?: unknown; model?: unknown; result?: unknown };
  try {
    body = JSON.parse(raw);
  } catch {
    return Response.json({ error: "Not JSON." }, { status: 400 });
  }
  const { kind, slug, job_id, model, result } = body;
  if (typeof model !== "string" || !/^(gemini|claude|gpt)-[a-z0-9.-]{1,60}$/.test(model))
    return Response.json({ error: "Unknown model." }, { status: 400 });
  if (!result || typeof result !== "object" || Array.isArray(result))
    return Response.json({ error: "Missing result." }, { status: 400 });
  const id = crypto.randomUUID();
  try {
    if ((kind === "profile" || kind === "funding") && typeof slug === "string" && /^[a-z0-9-]{1,120}$/.test(slug))
      await fileContribution({ id, kind, company_slug: slug, job_id: null, model, result });
    else if (kind === "job_analysis" && Number.isSafeInteger(job_id) && (job_id as number) > 0)
      await fileContribution({ id, kind, company_slug: null, job_id: job_id as number, model, result });
    else return Response.json({ error: "Say what the result is for." }, { status: 400 });
  } catch (e) {
    console.error(e);
    return Response.json({ error: "Couldn't save the result. Please try again later." }, { status: 502 });
  }
  return Response.json({ id });
}

export async function GET(req: Request) {
  const limit = rateLimit("ai-status", clientIp(req.headers), 60, 60_000);
  if (!limit.ok)
    return Response.json(
      { error: "Too many status checks. Please wait a minute." },
      { status: 429, headers: { "Cache-Control": "no-store", "Retry-After": String(limit.retryAfter) } },
    );
  const q = new URL(req.url).searchParams;
  const id = q.get("id") ?? "";
  try {
    const c = await getContribution(id);
    if (!c) return Response.json({ error: "Not found." }, { status: 404 });
    // Show the published result right away instead of after the page's 10-minute cache.
    if (c.status === "accepted" && c.company_slug) revalidatePath(`/c/${c.company_slug}`);
    if (c.status === "accepted" && c.job_id) {
      const page = q.get("page");
      if (page && /^\/c\/[a-z0-9-]+\/jobs\/\d+$/.test(page) && page.endsWith(`/jobs/${c.job_id}`)) revalidatePath(page);
    }
    return Response.json(c, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    return Response.json({ error: e instanceof Error ? e.message : "Failed" }, { status: 502 });
  }
}
