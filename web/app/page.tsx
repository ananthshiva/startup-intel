import { listCompanies } from "@/lib/db";
import { Legend } from "./Label";
import { CompanyList } from "./CompanyList";
import directory from "@/lib/directory.json";

export const revalidate = 600;

export default async function Home() {
  // A bad setting should show a message, not break the whole build.
  let companies: Awaited<ReturnType<typeof listCompanies>> = [];
  let problem: string | null = null;
  try {
    companies = await listCompanies();
  } catch (e) {
    problem = e instanceof Error ? e.message : String(e);
    console.error("Could not load companies:", problem);
  }
  const items = companies.map((c) => ({ slug: c.slug, name: c.name, website: c.website, roles: c.jobs?.[0]?.count ?? 0 }));
  const roles = items.reduce((n, c) => n + c.roles, 0);
  return (
    <>
      <h1>Startups that are hiring</h1>
      <p className="lead">
        Independent, sourced briefs on startups, with every open role linking to its original application page.
      </p>
      {!problem && (
        <div className="stats">
          <div className="stat">
            <a href="/startups">
              <strong>{(items.length + directory.length).toLocaleString("en-IN")}</strong>
            </a>
            <span>startups tracked</span>
          </div>
          <div className="stat">
            <strong>{items.length.toLocaleString("en-IN")}</strong>
            <span>with jobs synced daily</span>
          </div>
          <div className="stat">
            <strong>{roles.toLocaleString("en-IN")}</strong>
            <span>open roles</span>
          </div>
        </div>
      )}
      <Legend />
      {problem && <p className="warn">Couldn&apos;t load companies from the database. {problem}</p>}
      <CompanyList companies={items} />
      <p className="dir-link">
        Looking for smaller or earlier-stage startups?{" "}
        <a href="/startups">Browse {directory.length.toLocaleString("en-IN")} more Indian startups</a> with links to their
        own careers pages.
      </p>
    </>
  );
}
