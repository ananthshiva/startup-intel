// What a visitor's browser needs to build a company's AI profile with the
// visitor's own Gemini key: the prompt, made from the company's own pages,
// which we fetch here. The key itself never comes to this server.

import { getCompany } from "@/lib/db";
import { hasRecentAiProfile } from "@/lib/ai-profile";
import { profilePrompt } from "@/lib/ai-prompts";
import { fetchCompanyPages } from "@/lib/pages";
import { clientIp, hit as rateLimit } from "@/lib/ratelimit";

export async function GET(req: Request) {
  const limit = rateLimit("ai-profile-task", clientIp(req.headers), 20, 10 * 60_000);
  if (!limit.ok)
    return Response.json(
      { error: "Too many requests from this address. Please wait a few minutes." },
      { status: 429, headers: { "Cache-Control": "no-store", "Retry-After": String(limit.retryAfter) } },
    );
  const slug = new URL(req.url).searchParams.get("slug")?.slice(0, 120) ?? "";
  if (!/^[a-z0-9-]+$/.test(slug)) return Response.json({ error: "Pass a company slug." }, { status: 400 });
  try {
    const data = await getCompany(slug);
    if (!data?.company.website) return Response.json({ error: "Unknown company." }, { status: 404 });
    if (hasRecentAiProfile(data.claims)) return Response.json({ fresh: true });
    const pages = await fetchCompanyPages(data.company.website);
    if (!pages.length)
      return Response.json({ error: "We couldn't read this company's website (it may need JavaScript to show text)." }, { status: 422 });
    return Response.json(
      { fresh: false, company: data.company.name, pages: pages.length, prompt: profilePrompt(data.company.name, pages) },
      { headers: { "Cache-Control": "private, max-age=600" } },
    );
  } catch (e) {
    return Response.json({ error: e instanceof Error ? e.message : "Failed" }, { status: 502 });
  }
}
