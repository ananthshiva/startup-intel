import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { getCompany, type Claim, type JobWithAnalysisFlag as Job, type News } from "@/lib/db";
import { bySlug, sectorName, type DirectoryItem } from "@/lib/tracked";
import { Label, Legend } from "../../Label";
import FundingAndFounders from "./Funding";
import AtAGlance, { searchUrl } from "./AtAGlance";
import { mapProfile, mapRetrieved } from "@/lib/map-profiles";
import { researchedClaims } from "@/lib/researched-facts";
import BuildWithMyKey from "../../BuildWithMyKey";
import { describeModel, hasRecentAiProfile } from "@/lib/ai-profile";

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

// A tracked startup the daily fetch hasn't added to the database yet still gets
// a page: every field shows as Unavailable until a source is found.
async function load(slug: string) {
  const listed = bySlug.get(slug) ?? null;
  const data = await getCompany(slug).catch((e) => {
    if (!listed) throw e;
    console.error(`Could not load ${slug}:`, e);
    return null;
  });
  if (data) return { ...data, claims: [...data.claims, ...researchedClaims(slug, data.claims)], listed };
  if (!listed) return null;
  return { company: { id: 0, slug, name: listed.n, website: listed.w }, claims: researchedClaims(slug), jobs: [], news: [], listed };
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const data = await load((await params).slug);
  return {
    title: data ? `${data.company.name}: company brief${data.jobs.length ? " and open roles" : ""}` : "Not found",
    description: data
      ? `What ${data.company.name} sells, its funding, founders, investors and recent news, with a source for every fact.`
      : undefined,
  };
}

const SHORT_FIELDS = new Set(["products", "named_customers"]);

function ClaimRow({ c }: { c: Claim }) {
  if (c.label === "unavailable")
    return (
      <li className="claim">
        <Label label="unavailable" /> <span className="value muted">Not found on the company&apos;s own pages.</span>
      </li>
    );
  const stale = c.stale_after && new Date(c.stale_after) < new Date();
  return (
    <li className={`claim${stale ? " stale" : ""}`} title={c.sources ? `Source: ${c.sources.source_name}` : undefined}>
      <Label label={c.label} /> <span className="value">{c.value}</span>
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
          <div className="small">
            {c.extraction_method.startsWith("llm:") ? (
              <>
                Extracted by {describeModel(c.extraction_method).model}
                {describeModel(c.extraction_method).visitor ? ", run with a visitor's own AI key" : ""}; checked
                against the quoted text.
              </>
            ) : (
              <>Extracted by {c.extraction_method}; checked against the quoted text.</>
            )}
          </div>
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

function NewsItem({ n }: { n: News }) {
  return (
    <li>
      <a href={n.url} rel="nofollow noopener" target="_blank">
        {n.title}
      </a>
      <span className="meta">
        <Label label="reported" /> {n.outlet ?? "Unknown outlet"} · {fmtDate(n.published_at)}
      </span>
    </li>
  );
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
      {order.map((k) => {
        const items = groups.get(k)!.slice(0, k === "other" ? 6 : 10);
        const first = items.slice(0, 3);
        const rest = items.slice(3);
        return (
          <div key={k}>
            <h3>
              {NEWS_TITLES[k]}
              <span className="count">{items.length}</span>
            </h3>
            <ul className="news">
              {first.map((n) => (
                <NewsItem key={n.id} n={n} />
              ))}
            </ul>
            {rest.length > 0 && (
              <details className="more">
                <summary>Show {rest.length} more</summary>
                <ul className="news">
                  {rest.map((n) => (
                    <NewsItem key={n.id} n={n} />
                  ))}
                </ul>
              </details>
            )}
          </div>
        );
      })}
      <p className="muted small">
        Headlines are grouped by keywords in the headline itself. Read the article before relying on it.
      </p>
    </>
  );
}

// With no job board or careers page on file, fall back to a web search for the
// company's openings, as startup maps do.
const rolesSearchUrl = (c: DirectoryItem) =>
  `https://www.google.com/search?q=${encodeURIComponent([c.n, c.c, "careers open jobs"].filter(Boolean).join(" "))}`;

function JobsSection({ jobs, slug, listed }: { jobs: Job[]; slug: string; listed: DirectoryItem | null }) {
  if (!jobs.length && listed && !listed.y)
    return (
      <p className="muted">
        We don&apos;t read this company&apos;s job board yet, so its roles aren&apos;t listed here.{" "}
        {listed.j ? (
          <a href={listed.j} rel="noopener" target="_blank">
            {listed.b ? `See its jobs on ${listed.b} ↗` : "See its careers page ↗"}
          </a>
        ) : (
          <>
            We didn&apos;t find a careers page on its website, so this searches the web for its openings.
            <br />
            <a className="button roles-search" href={rolesSearchUrl(listed)} rel="noopener" target="_blank">
              View open roles ↗
            </a>
          </>
        )}
      </p>
    );
  if (!jobs.length) return <p className="muted">No open roles on its public job board right now.</p>;
  const groups = groupBy(jobs, (j) => j.department ?? "Other");
  return (
    <>
      {[...groups.entries()].map(([dept, js]) => (
        <div key={dept}>
          <h3>
            {dept}
            <span className="count">{js.length}</span>
          </h3>
          <ul className="jobs">
            {js.map((j) => (
              <li key={j.id}>
                <div className="job-main">
                  <a className="job-title" href={`/c/${slug}/jobs/${j.id}`}>
                    {j.title}
                  </a>
                  <span className="meta">
                    {[j.location, j.employment_type, j.compensation].filter(Boolean).join(" · ") || "Details on the posting"}
                  </span>
                </div>
                <div className="actions">
                  <a className="apply" href={`/c/${slug}/jobs/${j.id}`}>
                    {j.job_analyses ? "What they want →" : "Role details →"}
                  </a>
                  <a className="apply primary" href={j.apply_url} rel="noopener" target="_blank">
                    Apply ↗
                  </a>
                </div>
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
  const data = await load((await params).slug);
  if (!data) notFound();
  const { company, claims, jobs, news, listed } = data;
  const synced = !listed || listed.y === 1 || jobs.length > 0;
  const place = listed ? [listed.c, sectorName(listed.s)].filter(Boolean).join(" · ") : "";
  const byField = groupBy(claims, (c) => c.field);
  const initials = company.name
    .split(/[\s.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");
  const verified = claims.filter((c) => c.label === "verified").length;
  const map = mapProfile(company.slug);

  return (
    <article>
      <p className="crumbs">
        <a href="/">← All startups</a>
      </p>
      <div className="brief-head">
        <span className="avatar lg" aria-hidden>
          {initials}
        </span>
        <div>
          <h1>
            {company.name}
            {map?.stage && (
              <span className="stage-badge" title="Stage on the Bangalore Startup Map (Reported)">
                {map.stage}
              </span>
            )}
          </h1>
          {(company.website || place) && (
            <p>
              {company.website && (
                <a href={`https://${company.website}`} rel="noopener" target="_blank">
                  {company.website} ↗
                </a>
              )}
              {place && <span className="muted">{company.website ? " · " : ""}{place}</span>}
            </p>
          )}
        </div>
      </div>
      <p className="brief-actions">
        {company.website ? (
          <a className="button" href={`https://${company.website}`} rel="noopener" target="_blank">
            Visit website ↗
          </a>
        ) : (
          <a className="button" href={searchUrl(company.name)} rel="noopener" target="_blank" title="We don't have its website, so this searches the web for it">
            Find its website ↗
          </a>
        )}
      </p>
      <div className="facts-row">
        <span className="pill">{synced ? <><strong>{jobs.length}</strong> open roles</> : "Jobs not synced"}</span>
        <span className="pill">
          <strong>{news.length}</strong> recent headlines
        </span>
        <span className="pill">
          <strong>{verified}</strong> verified facts
        </span>
      </div>
      <Legend />
      {claims.length === 0 && news.length === 0 && (
        <p className="warn">
          We&apos;re still building this brief. Facts appear here within a few days, as we read the company&apos;s own
          website, Wikidata, Wikipedia and news, each with its source. Anything we can&apos;t find stays marked
          Unavailable.
        </p>
      )}

      <AtAGlance
        company={company.name}
        claims={claims}
        sector={listed ? sectorName(listed.s) : ""}
        map={map}
        mapRetrieved={mapRetrieved}
      />

      <nav className="toc" aria-label="On this page">
        <a href="#business">The business</a>
        <a href="#funding">Funding and founders</a>
        <a href="#news">Recent news</a>
        <a href="#roles">{synced ? `Open roles (${jobs.length})` : "Jobs"}</a>
      </nav>

      <section id="business">
        <h2>The business</h2>
        {company.id !== 0 && company.website && !hasRecentAiProfile(claims, 36500) && (
          <BuildWithMyKey task={{ kind: "profile", slug: company.slug }} label="Build the full profile" />
        )}
        {Object.entries(FIELD_TITLES).map(([field, title]) => {
          const rows = byField.get(field) ?? [{ field, label: "unavailable" } as Claim];
          const chips = SHORT_FIELDS.has(field) && rows.every((c) => c.label !== "unavailable" && (c.value ?? "").length < 40);
          return (
            <div key={field}>
              <h3>{title}</h3>
              <ul className={chips ? "claims chips" : "claims"}>
                {rows.map((c, i) => (
                  <ClaimRow key={i} c={c} />
                ))}
              </ul>
            </div>
          );
        })}
      </section>

      <FundingAndFounders claims={claims} openRoles={jobs.length} />
      {company.id !== 0 &&
        news.some((n) => ["funding", "financials", "acquisition"].includes(n.category)) &&
        !claims.some((c) => c.field === "funding_round") && (
          <BuildWithMyKey task={{ kind: "funding", slug: company.slug }} label="Read its funding news" />
        )}

      <section id="news">
        <h2>Recent news</h2>
        <NewsSection news={news} />
      </section>

      <section id="roles">
        <h2>
          Open roles{synced && <span className="count">{jobs.length}</span>}
        </h2>
        <JobsSection jobs={jobs} slug={company.slug} listed={listed} />
      </section>

      <section className="quiet muted small">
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
