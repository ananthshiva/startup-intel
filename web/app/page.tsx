import { finishedSlugs, listCompanies } from "@/lib/db";
import { bySlug, sectorName, tracked } from "@/lib/tracked";
import { Legend } from "./Label";
import { CompanyList, type CompanyItem } from "./CompanyList";

export const revalidate = 600;

export default async function Home() {
  // A bad setting should show a message, not break the whole build.
  let companies: Awaited<ReturnType<typeof listCompanies>> = [];
  let problem: string | null = null;
  let finished: Set<string> | null = null;
  try {
    [companies, finished] = await Promise.all([listCompanies(), finishedSlugs()]);
  } catch (e) {
    problem = e instanceof Error ? e.message : String(e);
    console.error("Could not load companies:", problem);
  }
  const extra = (slug: string) => {
    const d = bySlug.get(slug);
    const city = d?.c ?? "";
    const sector = d ? sectorName(d.s) : "";
    return { place: [city, sector].filter(Boolean).join(" · "), city, sector, synced: d ? d.y === 1 : true };
  };
  // Only startups whose full intel run has finished are listed (see finishedSlugs).
  const listed = (slug: string) => !finished || finished.has(slug);
  const items: CompanyItem[] = companies.filter((c) => listed(c.slug)).map((c) => ({
    slug: c.slug,
    name: c.name,
    website: c.website,
    roles: c.jobs?.[0]?.count ?? 0,
    ...extra(c.slug),
  }));
  // Before intel runs exist (or if the database can't be read), fall back to every tracked startup.
  if (!finished) {
    const seen = new Set(items.map((c) => c.slug));
    for (const d of tracked)
      if (!seen.has(d.l)) items.push({ slug: d.l, name: d.n, website: d.w, roles: 0, ...extra(d.l) });
  }
  items.sort((a, b) => a.name.localeCompare(b.name, "en", { sensitivity: "base" }));
  const roles = items.reduce((n, c) => n + c.roles, 0);
  const hiring = items.filter((c) => c.roles > 0).length;
  return (
    <div className="home wide">
      <div className="hero">
      <h1>Know the startup before you apply</h1>
      <p className="lead">
        Independent, sourced briefs on {items.length.toLocaleString("en-IN")} Indian startups: what they sell, funding,
        founders, investors and recent news. Where we can read a startup&apos;s job board, its open roles link to the
        original application page.
        {finished && " We list a startup once every source has been checked for it; more are added each day."}
      </p>
      </div>
      <div className="stats">
        <div className="stat">
          <strong>{items.length.toLocaleString("en-IN")}</strong>
          <span>startup briefs</span>
        </div>
        {!problem && (
          <>
            <div className="stat">
              <strong>{hiring}</strong>
              <span>with synced jobs</span>
            </div>
            <div className="stat">
              <strong>{roles.toLocaleString("en-IN")}</strong>
              <span>open roles</span>
            </div>
          </>
        )}
      </div>
      <Legend />
      {problem && <p className="warn">Couldn&apos;t load jobs from the database, so open roles aren&apos;t shown. {problem}</p>}
      <CompanyList companies={items} />
      <p className="dir-link">
        Looking for careers pages? <a href="/startups">The directory</a> lists every startup with a link to its own
        careers page and where we found it.
      </p>
    </div>
  );
}
