// What a visitor's browser needs to read a company's funding headlines with
// the visitor's own Gemini key: the prompt, and each numbered headline's URL
// so the checker can line the answer up with the headlines it holds.

import { getCompany } from "@/lib/db";
import { fundingPrompt } from "@/lib/ai-prompts";
import { clientIp, hit as rateLimit } from "@/lib/ratelimit";

const FUNDING_CATEGORIES = ["funding", "financials", "acquisition"];

export async function GET(req: Request) {
  const limit = rateLimit("ai-funding-task", clientIp(req.headers), 30, 10 * 60_000);
  if (!limit.ok)
    return Response.json(
      { error: "Too many requests from this address. Please wait a few minutes." },
      { status: 429, headers: { "Cache-Control": "no-store", "Retry-After": String(limit.retryAfter) } },
    );
  const slug = new URL(req.url).searchParams.get("slug")?.slice(0, 120) ?? "";
  if (!/^[a-z0-9-]+$/.test(slug)) return Response.json({ error: "Pass a company slug." }, { status: 400 });
  try {
    const data = await getCompany(slug);
    if (!data) return Response.json({ error: "Unknown company." }, { status: 404 });
    const news = data.news.filter((n) => FUNDING_CATEGORIES.includes(n.category));
    if (!news.length) return Response.json({ none: true });
    return Response.json(
      { none: false, urls: news.map((n) => n.url), prompt: fundingPrompt(data.company.name, news.map((n) => n.title)) },
      { headers: { "Cache-Control": "no-store" } },
    );
  } catch (e) {
    return Response.json({ error: e instanceof Error ? e.message : "Failed" }, { status: 502 });
  }
}
