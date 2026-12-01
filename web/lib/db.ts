// Read-only access to Supabase through its REST API, using the public anon key.
// Row-level security makes every table read-only to this key.

const URL = process.env.SUPABASE_URL;
const KEY = process.env.SUPABASE_ANON_KEY;
const REVALIDATE = 3600; // rebuild a page at most once an hour

export const configured = Boolean(URL && KEY);

async function get<T>(path: string): Promise<T[]> {
  if (!configured) return [];
  const res = await fetch(`${URL}/rest/v1/${path}`, {
    headers: { apikey: KEY!, Authorization: `Bearer ${KEY}` },
    next: { revalidate: REVALIDATE },
  });
  if (!res.ok) throw new Error(`Supabase ${res.status}: ${await res.text()}`);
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
  sources: { url: string; source_name: string; retrieved_at: string } | null;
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

export const listCompanies = () =>
  get<Company & { jobs: { count: number }[] }>(
    "companies?select=id,slug,name,website,jobs(count)&jobs.closed_at=is.null&order=name",
  );

export async function getCompany(slug: string) {
  const [c] = await get<Company>(`companies?select=id,slug,name,website&slug=eq.${encodeURIComponent(slug)}`);
  if (!c) return null;
  const [claims, jobs, news] = await Promise.all([
    get<Claim>(
      `claims?select=field,value,label,quote,method_note,extraction_method,stale_after,created_at,sources(url,source_name,retrieved_at)` +
        `&company_id=eq.${c.id}&superseded_by=is.null&order=id`,
    ),
    get<Job>(
      `jobs?select=id,title,location,department,employment_type,compensation,posting_url,apply_url,last_seen_at,job_boards(ats)` +
        `&company_id=eq.${c.id}&closed_at=is.null&order=department.nullslast,title`,
    ),
    get<News>(
      `news_items?select=id,title,url,outlet,published_at,category,amount` +
        `&company_id=eq.${c.id}&hidden=is.false&order=published_at.desc.nullslast&limit=40`,
    ),
  ]);
  return { company: c, claims, jobs, news };
}
