// Daily refresh, started by Vercel Cron (web/vercel.json) because GitHub never
// ran this repository's scheduled workflows. Starts the fetchers on GitHub
// Actions; analyse-jobs and build-funding follow on their own (workflow_run)
// once fetch-jobs and fetch-news finish.
//
// Needs CRON_SECRET on the server: Vercel sends it as a bearer token with each
// cron call, so nobody else can start the runs. Uses GITHUB_DISPATCH_TOKEN, as
// the add-a-company flow does.

import { dispatch } from "@/lib/db";

export const dynamic = "force-dynamic";

// gather-intel.yml is the intel service: every source for a few companies a day, and
// it gets the Gemini quota. The others keep every listed company's jobs, news and
// rule-based facts fresh without AI.
const DAILY = ["fetch-jobs.yml", "fetch-news.yml", "build-profiles.yml", "process-requests.yml", "gather-intel.yml"];

export async function GET(req: Request) {
  const secret = process.env.CRON_SECRET?.trim();
  if (!secret) return Response.json({ error: "CRON_SECRET isn't set on this deployment." }, { status: 503 });
  if (req.headers.get("authorization") !== `Bearer ${secret}`) return Response.json({ error: "Unauthorized" }, { status: 401 });

  const started: Record<string, boolean> = {};
  for (const w of DAILY) started[w] = await dispatch(w);
  const ok = Object.values(started).every(Boolean);
  if (!ok) console.error("Daily refresh: some workflows didn't start", started);
  return Response.json({ started }, { status: ok ? 200 : 502 });
}
