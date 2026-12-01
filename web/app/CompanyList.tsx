"use client";

import { useMemo, useState } from "react";

export type CompanyItem = { slug: string; name: string; website: string | null; roles: number };

const initials = (name: string) =>
  name
    .split(/[\s.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");

export function CompanyList({ companies }: { companies: CompanyItem[] }) {
  const [q, setQ] = useState("");
  const [hiringOnly, setHiringOnly] = useState(false);
  const [sort, setSort] = useState<"name" | "roles">("name");

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const xs = companies.filter(
      (c) =>
        (!hiringOnly || c.roles > 0) &&
        (!needle || c.name.toLowerCase().includes(needle) || (c.website ?? "").toLowerCase().includes(needle)),
    );
    return sort === "roles" ? [...xs].sort((a, b) => b.roles - a.roles || a.name.localeCompare(b.name)) : xs;
  }, [companies, q, hiringOnly, sort]);

  return (
    <>
      <div className="toolbar">
        <label className="search">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden>
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <input
            type="search"
            placeholder="Search companies"
            aria-label="Search companies"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
        <label className="toggle">
          <input type="checkbox" checked={hiringOnly} onChange={(e) => setHiringOnly(e.target.checked)} />
          Hiring now
        </label>
        <select className="sort" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as "name" | "roles")}>
          <option value="name">A to Z</option>
          <option value="roles">Most open roles</option>
        </select>
      </div>
      {shown.length === 0 ? (
        <p className="empty">No companies match &ldquo;{q}&rdquo;.</p>
      ) : (
        <ul className="companies">
          {shown.map((c) => (
            <li key={c.slug}>
              <a className="company" href={`/c/${c.slug}`}>
                <span className="avatar" aria-hidden>
                  {initials(c.name)}
                </span>
                <span>
                  <span className="name">{c.name}</span>
                  <span className={`sub${c.roles ? "" : " none"}`}>
                    {c.roles ? `${c.roles} open role${c.roles === 1 ? "" : "s"}` : "No open roles"}
                  </span>
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
