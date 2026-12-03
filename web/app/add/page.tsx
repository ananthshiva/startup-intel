import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { fileRequest, getCompany, listCompanies, startProcessing } from "@/lib/db";
import { baseDomain, findCompany, titleScore } from "@/lib/lookup";
import { clientIp, hit as rateLimit } from "@/lib/ratelimit";
import { withTracked } from "@/lib/tracked";
import OwnKeyField from "./OwnKeyField";

export const metadata: Metadata = { title: "Add a company" };
export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const one = (v: string | string[] | undefined, max: number) => (Array.isArray(v) ? v[0] : v)?.trim().slice(0, max) || "";
// Job sites never become a company's website, and we never fetch them.
const JOB_SITE = /(^|\.)(linkedin\.com|naukri\.com|indeed\.(com|co\.in)|glassdoor\.(com|co\.in)|instahyre\.com|wellfound\.com|foundit\.in|iimjobs\.com|hirist\.(com|tech)|cutshort\.io)$/;

async function submit(form: FormData) {
  "use server";
  // Each request starts a GitHub Actions run, so one address gets a handful.
  if (!rateLimit("add", clientIp(await headers()), 5, 10 * 60_000).ok) redirect("/add?error=busy");
  const company = String(form.get("company") ?? "").trim().slice(0, 120);
  if (company.length < 2) redirect("/add?error=name");
  let website = String(form.get("website") ?? "").trim().slice(0, 200);
  website = website ? baseDomain(website) : "";
  if (JOB_SITE.test(website)) website = "";
  const title = String(form.get("title") ?? "").trim().slice(0, 200);
  const url = String(form.get("url") ?? "").trim().slice(0, 500);
  const id = crypto.randomUUID();
  try {
    await fileRequest({
      id,
      company_name: company,
      website: website || null,
      role_title: title || null,
      posting_url: /^https?:\/\//.test(url) ? url : null,
      own_key: form.get("own_key") === "1",
    });
  } catch (e) {
    // The database caps new requests per hour (migration 0013).
    if (e instanceof Error && e.message.includes("Too many company requests")) redirect("/add?error=busy");
    throw e;
  }
  await startProcessing();
  redirect(`/add/${id}`);
}

export default async function AddPage({ searchParams }: Props) {
  const q = await searchParams;
  const company = one(q.company, 120);
  const title = one(q.title, 200);
  const url = one(q.url, 500);
  let domain = one(q.domain, 200);
  if (domain && JOB_SITE.test(baseDomain(domain))) domain = "";

  // Already covered: go straight to the role, or the brief.
  if (company || domain) {
    const hit = findCompany(withTracked(await listCompanies()), company ? [company] : [], domain || null);
    if (hit) {
      const data = "tracked" in hit ? null : await getCompany(hit.slug);
      const role = title && data ? data.jobs.find((j) => titleScore(title, j.title) >= 0.75) : null;
      redirect(role ? `/c/${hit.slug}/jobs/${role.id}` : `/c/${hit.slug}`);
    }
  }

  return (
    <article>
      <p className="eyebrow">Add a company</p>
      <h1>{company ? `Add ${company} to startup-intel` : "Add a company to startup-intel"}</h1>
      <p className="lead">
        We&apos;ll check it&apos;s a startup we cover, find its website and public job board, build its sourced brief, and
        look for this role. It usually takes a few minutes.
      </p>
      {q.error === "name" && <p className="warn">Please enter the company&apos;s name.</p>}
      {q.error === "busy" && (
        <p className="warn">We&apos;re getting a lot of requests right now. Please try again in a few minutes.</p>
      )}
      <section>
        <form action={submit} className="add-form">
          <label>
            Company name
            <input name="company" defaultValue={company} required minLength={2} maxLength={120} />
          </label>
          <label>
            Company website <span className="muted small">(optional, helps us find the right company)</span>
            <input name="website" defaultValue={domain} placeholder="example.com" maxLength={200} />
          </label>
          <label>
            Role you were looking at <span className="muted small">(optional)</span>
            <input name="title" defaultValue={title} maxLength={200} />
          </label>
          <input type="hidden" name="url" value={url} />
          <OwnKeyField />
          <button type="submit" className="button">Add to startup-intel</button>
        </form>
      </section>
      <p className="muted small">
        We only use public sources: the company&apos;s own website, its public job board, registries and news. We never
        read LinkedIn or Naukri, so the role appears here only if the company also lists it on its own board.
      </p>
    </article>
  );
}
