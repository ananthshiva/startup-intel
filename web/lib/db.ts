// Read-only access to Supabase through its REST API, using the public anon key.
// Row-level security makes every table read-only to this key.

const URL = process.env.SUPABASE_URL?.trim().replace(/\/+$/, "").replace(/\/rest\/v1$/, "");
const KEY = process.env.SUPABASE_ANON_KEY?.trim();
const REVALIDATE = 600; // refresh data at most every 10 minutes

export const configured = Boolean(URL && KEY);

// The project URL looks like https://abcdefgh.supabase.co, not a dashboard link.
export const configProblem: string | null = !configured
  ? "SUPABASE_URL and SUPABASE_ANON_KEY are not set."
  : !/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(URL!) && !URL!.startsWith("http://127.0.0.1")
    ? `SUPABASE_URL should look like https://<project-ref>.supabase.co, but it is "${URL}".`
    : null;

async function get<T>(path: string): Promise<T[]> {
  if (configProblem) throw new Error(configProblem);
  const res = await fetch(`${URL}/rest/v1/${path}`, {
    headers: { apikey: KEY!, Authorization: `Bearer ${KEY}` },
    next: { revalidate: REVALIDATE },
  });
  const type = res.headers.get("content-type") ?? "";
  if (!res.ok || !type.includes("json")) {
    const body = (await res.text()).slice(0, 200);
    throw new Error(`Supabase returned ${res.status} ${type || "no content type"} for ${path.split("?")[0]}: ${body}`);
  }
  return res.json();
}

export type Label = "verified" | "reported" | "estimate" | "unavailable";

export type Company = { id: number; slug: string; name: string; website: string | null };

export type Claim = {
  field: string;
  value: string | null;
  label: Label;
  quote: string | null;
  method_note: string | null;
  extraction_method: string;
  stale_after: string | null;
  created_at: string;
  sources: { url: string; source_name: string; retrieved_at: string; published_at: string | null } | null;
};

export type Job = {
  id: number;
  title: string;
  location: string | null;
  department: string | null;
  employment_type: string | null;
  compensation: string | null;
  posting_url: string;
  apply_url: string;
  last_seen_at: string;
  job_boards: { ats: string } | null;
};

export type News = {
  id: number;
  title: string;
  url: string;
  outlet: string | null;
  published_at: string | null;
  category: string;
  amount: string | null;
};

export type IntelRun = {
  finished_at: string | null;
  score: number | null;
  complete: boolean;
  coverage: Record<string, string | null> | null;
};

export type JobWithAnalysisFlag = Job & { job_analyses: { model: string } | null };

// Supabase caps rows per request (1,000 by default), and we track more companies than that.
async function getAll<T>(path: string, page = 1000): Promise<T[]> {
  const out: T[] = [];
  for (;;) {
    const rows = await get<T>(`${path}&limit=${page}&offset=${out.length}`);
    if (!rows.length) return out;
    out.push(...rows);
  }
}

export const listCompanies = () =>
  getAll<Company & { jobs: { count: number }[] }>(
    "companies?select=id,slug,name,website,jobs(count)&jobs.closed_at=is.null&order=name,id",
  );

// Slugs of startups whose full intel run (fetchers/gather.py) has finished complete at least once.
// Only these are listed on the site; every other brief stays reachable by its URL.
// null means callers list everything: intel_runs can't be read yet (migration 0017 not applied),
// or fewer than MIN_FINISHED startups have finished.
const MIN_FINISHED = 50;
export async function finishedSlugs(): Promise<Set<string> | null> {
  try {
    const rows = await getAll<{ companies: { slug: string } | null }>(
      "intel_runs?select=companies(slug)&complete=is.true&finished_at=not.is.null&order=id",
    );
    const done = new Set(rows.map((r) => r.companies?.slug).filter((x): x is string => Boolean(x)));
    // Until enough startups have finished, a finished-only list would look empty: list everyone.
    return done.size >= MIN_FINISHED ? done : null;
  } catch (e) {
    console.error("Could not read intel runs, listing every startup:", e instanceof Error ? e.message : e);
    return null;
  }
}

export async function getCompany(slug: string) {
  const [c] = await get<Company>(`companies?select=id,slug,name,website&slug=eq.${encodeURIComponent(slug)}`);
  if (!c) return null;
  const [claims, jobs, news, runs] = await Promise.all([
    get<Claim>(
      `claims?select=field,value,label,quote,method_note,extraction_method,stale_after,created_at,sources(url,source_name,retrieved_at,published_at)` +
        `&company_id=eq.${c.id}&superseded_by=is.null&order=id`,
    ),
    get<JobWithAnalysisFlag>(
      `jobs?select=id,title,location,department,employment_type,compensation,posting_url,apply_url,last_seen_at,job_boards(ats),job_analyses(model)` +
        `&company_id=eq.${c.id}&closed_at=is.null&order=department.nullslast,title`,
    ),
    get<News>(
      `news_items?select=id,title,url,outlet,published_at,category,amount` +
        `&company_id=eq.${c.id}&hidden=is.false&order=published_at.desc.nullslast&limit=40`,
    ),
    // The latest finished full intel run (fetchers/gather.py); none before migration 0017 or the first run.
    get<IntelRun>(
      `intel_runs?select=finished_at,score,complete,coverage&company_id=eq.${c.id}&finished_at=not.is.null` +
        `&order=started_at.desc&limit=1`,
    ).catch(() => [] as IntelRun[]),
  ]);
  return { company: c, claims, jobs, news, intel: runs[0] ?? null };
}

export type Skill = { name: string; importance: "required" | "preferred"; category: string; quote: string };
export type Quoted = { text: string; quote: string };
export type Analysis = {
  skills: Skill[];
  experience: Quoted | null;
  responsibilities: Quoted[];
  model: string;
  analysed_at: string;
};

export async function getJob(slug: string, id: string) {
  if (!/^\d+$/.test(id)) return null;
  const [c] = await get<Company>(`companies?select=id,slug,name,website&slug=eq.${encodeURIComponent(slug)}`);
  if (!c) return null;
  const [job] = await get<Job & { description_text: string | null; closed_at: string | null; job_analyses: Analysis | null }>(
    `jobs?select=id,title,location,department,employment_type,compensation,posting_url,apply_url,last_seen_at,closed_at,description_text,` +
      `job_boards(ats),job_analyses(skills,experience,responsibilities,model,analysed_at)&id=eq.${id}&company_id=eq.${c.id}`,
  );
  return job ? { company: c, job } : null;
}

// ---- Company requests (from the extension's "Add to startup-intel") -------
// The anon key may insert a request and read one back by id, nothing else.

export type RequestStatus = {
  company_name: string;
  role_title: string | null;
  status: "pending" | "added" | "exists" | "no_website" | "not_a_fit" | "failed";
  company_slug: string | null;
  role_job_id: number | null;
  note: string | null;
  created_at: string;
  processed_at: string | null;
};

export async function fileRequest(r: {
  id: string;
  company_name: string;
  website: string | null;
  role_title: string | null;
  posting_url: string | null;
}) {
  if (configProblem) throw new Error(configProblem);
  const res = await fetch(`${URL}/rest/v1/company_requests`, {
    method: "POST",
    headers: { apikey: KEY!, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json", Prefer: "return=minimal" },
    body: JSON.stringify(r),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Supabase returned ${res.status}: ${(await res.text()).slice(0, 200)}`);
}

export async function getRequest(id: string): Promise<RequestStatus | null> {
  if (configProblem) throw new Error(configProblem);
  if (!/^[0-9a-f-]{36}$/.test(id)) return null;
  const res = await fetch(`${URL}/rest/v1/rpc/request_status`, {
    method: "POST",
    headers: { apikey: KEY!, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ request_id: id }),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Supabase returned ${res.status}: ${(await res.text()).slice(0, 200)}`);
  const rows = (await res.json()) as RequestStatus[];
  return rows[0] ?? null;
}

// ---- Company details from a LinkedIn company page (the extension's Save) ---
// The anon key may only insert; fetchers/process_page_facts.py checks them.

export async function filePageFacts(r: {
  id: string;
  company_slug: string;
  source_url: string;
  page_name: string | null;
  facts: Record<string, { value: string; quote: string }>;
}) {
  if (configProblem) throw new Error(configProblem);
  const res = await fetch(`${URL}/rest/v1/page_facts`, {
    method: "POST",
    headers: { apikey: KEY!, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json", Prefer: "return=minimal" },
    body: JSON.stringify(r),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Supabase returned ${res.status}: ${(await res.text()).slice(0, 200)}`);
}

// Start the request processor on GitHub Actions right away, instead of
// waiting for its hourly run. Needs GITHUB_DISPATCH_TOKEN on the server: a
// fine-grained token for this repository with "Actions: read and write".
// Without it, requests are still picked up by the hourly run.
export const startProcessing = () => dispatch("process-requests.yml");

export async function dispatch(workflow: string): Promise<boolean> {
  const token = process.env.GITHUB_DISPATCH_TOKEN?.trim();
  const repo = process.env.GITHUB_REPOSITORY?.trim() || "ananthshiva/startup-intel";
  if (!token) return false;
  try {
    const res = await fetch(`https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28" },
      body: JSON.stringify({ ref: "main" }),
      cache: "no-store",
    });
    if (!res.ok) console.error(`Workflow dispatch returned ${res.status}: ${(await res.text()).slice(0, 200)}`);
    return res.ok;
  } catch (e) {
    console.error("Workflow dispatch failed", e);
    return false;
  }
}
