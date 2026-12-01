import { configured, listCompanies } from "@/lib/db";
import { Legend } from "./Label";

export const revalidate = 3600;

export default async function Home() {
  const companies = await listCompanies();
  return (
    <>
      <h1>Startups that are hiring</h1>
      <p className="lead">
        Independent, sourced briefs on startups, with every open role linking to its original application page.
      </p>
      <Legend />
      {!configured && <p className="warn">The database isn&apos;t connected yet. Set SUPABASE_URL and SUPABASE_ANON_KEY.</p>}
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
