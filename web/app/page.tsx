import { listCompanies } from "@/lib/db";
import { Legend } from "./Label";

export const revalidate = 3600;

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
  return (
    <>
      <h1>Startups that are hiring</h1>
      <p className="lead">
        Independent, sourced briefs on startups, with every open role linking to its original application page.
      </p>
      <Legend />
      {problem && <p className="warn">Couldn&apos;t load companies from the database. {problem}</p>}
      <ul className="companies">
        {companies.map((c) => (
          <li key={c.slug}>
            <a href={`/c/${c.slug}`}>{c.name}</a>
            <span className="muted"> · {c.jobs?.[0]?.count ?? 0} open roles</span>
          </li>
        ))}
      </ul>
    </>
  );
}
