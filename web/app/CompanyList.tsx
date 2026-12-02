"use client";

import { useMemo, useState } from "react";

// place: city and sector, when known. synced: we read its job board, so "no open roles" is a fact.
export type CompanyItem = { slug: string; name: string; website: string | null; roles: number; place: string; synced: boolean };

const PAGE = 60;

const initials = (name: string) =>
  name
    .split(/[\s.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");

function sub(c: CompanyItem) {
  if (c.roles) return `${c.roles} open role${c.roles === 1 ? "" : "s"}`;
  if (c.synced) return c.place ? `No open roles · ${c.place}` : "No open roles";
  return c.place || "Company brief";
}

export function CompanyList({ companies }: { companies: CompanyItem[] }) {
  const [q, setQ] = useState("");
  const [hiringOnly, setHiringOnly] = useState(false);
  const [sort, setSort] = useState<"name" | "roles">("roles");
  const [limit, setLimit] = useState(PAGE);

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const xs = companies.filter(
      (c) =>
        (!hiringOnly || c.roles > 0) &&
        (!needle ||
          c.name.toLowerCase().includes(needle) ||
          (c.website ?? "").toLowerCase().includes(needle) ||
          c.place.toLowerCase().includes(needle)),
    );
    // Exact and prefix name matches first, so "zepto" finds Zepto before "Zeptonow"-style namesakes.
    const rank = (c: CompanyItem) => {
      const n = c.name.toLowerCase();
      return !needle ? 0 : n === needle ? 0 : n.startsWith(needle) ? 1 : 2;
    };
    return [...xs].sort(
      (a, b) =>
        rank(a) - rank(b) ||
        (sort === "roles" ? b.roles - a.roles : 0) ||
        a.name.localeCompare(b.name, "en", { sensitivity: "base" }),
    );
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
            placeholder="Search startups by name, website, city or sector"
            aria-label="Search startups"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setLimit(PAGE);
            }}
          />
        </label>
        <label className="toggle">
          <input
            type="checkbox"
            checked={hiringOnly}
            onChange={(e) => {
              setHiringOnly(e.target.checked);
              setLimit(PAGE);
            }}
          />
          Hiring now
        </label>
        <select className="sort" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as "name" | "roles")}>
          <option value="roles">Most open roles</option>
          <option value="name">A to Z</option>
        </select>
      </div>
      <p className="dir-count">
        {shown.length.toLocaleString("en-IN")} startup{shown.length === 1 ? "" : "s"}
      </p>
      {shown.length === 0 ? (
        <p className="empty">No startups match &ldquo;{q}&rdquo;.</p>
      ) : (
        <ul className="companies">
          {shown.slice(0, limit).map((c) => (
            <li key={c.slug}>
              <a className="company" href={`/c/${c.slug}`}>
                <span className="avatar" aria-hidden>
                  {initials(c.name)}
                </span>
                <span>
                  <span className="name">{c.name}</span>
                  <span className={`sub${c.roles ? "" : " none"}`}>{sub(c)}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}
      {shown.length > limit && (
        <button className="more" onClick={() => setLimit(limit + PAGE * 2)}>
          Show more ({(shown.length - limit).toLocaleString("en-IN")} left)
        </button>
      )}
    </>
  );
}
