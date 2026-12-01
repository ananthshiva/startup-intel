import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { getCompany, type Claim, type JobWithAnalysisFlag as Job, type News } from "@/lib/db";
import { Label, Legend } from "../../Label";
import FundingAndFounders from "./Funding";

export const revalidate = 600;

type Props = { params: Promise<{ slug: string }> };

const FIELD_TITLES: Record<string, string> = {
  what_it_sells: "What it sells",
  customers: "Who its customers are",
  products: "Products and services",
  named_customers: "Customers and partners it names",
};

const NEWS_TITLES: Record<string, string> = {
  funding: "Funding and valuation",
  layoffs: "Layoffs",
  acquisition: "Acquisitions",
  leadership: "Leadership changes",
  financials: "Revenue and profitability",
  legal: "Regulatory and legal",
  partnership: "Partnerships",
  other: "Other news",
};

const fmtDate = (s: string | null) =>
  s ? new Date(s).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "date unknown";

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const data = await getCompany((await params).slug);
  return { title: data ? `${data.company.name}: company brief and open roles` : "Not found" };
}

function ClaimRow({ c }: { c: Claim }) {
  if (c.label === "unavailable")
    return (
      <li className="claim">
        <Label label="unavailable" /> <span className="muted">Not found on the company&apos;s own pages.</span>
      </li>
    );
  const stale = c.stale_after && new Date(c.stale_after) < new Date();
  return (
    <li className={`claim${stale ? " stale" : ""}`}>
      <Label label={c.label} /> {c.value}
      {c.sources && (
        <details>
          <summary>
            Source: {c.sources.source_name}, retrieved {fmtDate(c.sources.retrieved_at)}
            {stale ? " (due for re-check)" : ""}
          </summary>
          {c.quote && <blockquote>&ldquo;{c.quote}&rdquo;</blockquote>}
          <a href={c.sources.url} rel="nofollow noopener" target="_blank">
            {c.sources.url}
          </a>
          <div className="muted small">Extracted by {c.extraction_method}; checked against the quoted text.</div>
        </details>
      )}
    </li>
  );
}

function groupBy<T>(xs: T[], key: (x: T) => string) {
  const m = new Map<string, T[]>();
  for (const x of xs) m.set(key(x), [...(m.get(key(x)) ?? []), x]);
  return m;
}

function NewsSection({ news }: { news: News[] }) {
  if (!news.length)
    return (
      <p>
        <Label label="unavailable" /> <span className="muted">No headlines naming this company in the last 6 months.</span>
      </p>
    );
  const groups = groupBy(news, (n) => n.category);
  const order = Object.keys(NEWS_TITLES).filter((k) => groups.has(k));
  return (
    <>
      {order.map((k) => (
        <div key={k}>
          <h3>{NEWS_TITLES[k]}</h3>
          <ul className="news">
            {groups.get(k)!.slice(0, k === "other" ? 6 : 10).map((n) => (
              <li key={n.id}>
                <Label label="reported" />{" "}
                <a href={n.url} rel="nofollow noopener" target="_blank">
                  {n.title}
                </a>
                <span className="muted">
                  {" "}
                  · {n.outlet ?? "unknown outlet"}, {fmtDate(n.published_at)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="muted small">
        Headlines are grouped by keywords in the headline itself. Read the article before relying on it.
      </p>
    </>
  );
}

function JobsSection({ jobs, slug }: { jobs: Job[]; slug: string }) {
  if (!jobs.length) return <p className="muted">No open roles on its public job board right now.</p>;
  const groups = groupBy(jobs, (j) => j.department ?? "Other");
  return (
    <>
      {[...groups.entries()].map(([dept, js]) => (
        <div key={dept}>
          <h3>
            {dept} <span className="muted">({js.length})</span>
          </h3>
          <ul className="jobs">
            {js.map((j) => (
              <li key={j.id}>
                <a href={j.posting_url} rel="noopener" target="_blank">
                  {j.title}
                </a>
                <span className="muted">
                  {j.location ? ` · ${j.location}` : ""}
                  {j.employment_type ? ` · ${j.employment_type}` : ""}
                  {j.compensation ? ` · ${j.compensation}` : ""}
                </span>{" "}
                {j.job_analyses && (
                  <a className="apply" href={`/c/${slug}/jobs/${j.id}`}>
                    What they want →
                  </a>
                )}{" "}
                <a className="apply" href={j.apply_url} rel="noopener" target="_blank">
                  Apply ↗
                </a>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="muted small">
        <Label label="verified" /> As posted on the company&apos;s own job board, checked daily.
      </p>
    </>
  );
}

export default async function CompanyPage({ params }: Props) {
  const data = await getCompany((await params).slug);
  if (!data) notFound();
  const { company, claims, jobs, news } = data;
  const byField = groupBy(claims, (c) => c.field);

  return (
    <article>
      <h1>{company.name}</h1>
      {company.website && (
        <p>
          <a href={`https://${company.website}`} rel="noopener" target="_blank">
            {company.website}
          </a>
        </p>
      )}
      <Legend />

      <section>
        <h2>The business</h2>
        {Object.entries(FIELD_TITLES).map(([field, title]) => (
          <div key={field}>
            <h3>{title}</h3>
            <ul className="claims">
              {(byField.get(field) ?? [{ field, label: "unavailable" } as Claim]).map((c, i) => (
                <ClaimRow key={i} c={c} />
              ))}
            </ul>
          </div>
        ))}
      </section>

      <FundingAndFounders claims={claims} openRoles={jobs.length} />

      <section>
        <h2>Recent news</h2>
        <NewsSection news={news} />
      </section>

      <section>
        <h2>Open roles ({jobs.length})</h2>
        <JobsSection jobs={jobs} slug={company.slug} />
      </section>

      <section className="muted small">
        <h2>Not covered yet</h2>
        <p>
          Revenue from company filings, and competitors, are coming next.
          Until then, they are shown as nothing rather than as a guess.
        </p>
        <p>
          Spotted a mistake?{" "}
          <a
            href={`https://github.com/ananthshiva/startup-intel/issues/new?title=${encodeURIComponent(
              `Error on ${company.name} brief`,
            )}`}
          >
            Report an error
          </a>
          .
        </p>
      </section>
    </article>
  );
}
