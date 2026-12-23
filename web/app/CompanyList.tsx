"use client";

import { useMemo, useState } from "react";
import { initials, tint } from "@/lib/avatar";

// place: city and sector, when known. synced: we read its job board, so "no open roles" is a fact.
export type CompanyItem = {
  slug: string;
  name: string;
  website: string | null;
  roles: number;
  place: string;
  city?: string;
  sector?: string;
  synced: boolean;
};

const PAGE = 60;

// "Observe AI" finds Observe.AI and "bengaluru fintech" finds fintechs in Bengaluru:
// punctuation is ignored and every word must match the name, website, city or sector.
const flat = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "");
const words = (s: string) => s.toLowerCase().split(/\s+/).map(flat).filter(Boolean);

function sub(c: CompanyItem) {
  if (c.city || c.sector) return c.city || "";
  return c.place || (c.synced && !c.roles ? "No open roles" : "Company brief");
}

export function CompanyList({ companies }: { companies: CompanyItem[] }) {
  const [q, setQ] = useState("");
  const [hiringOnly, setHiringOnly] = useState(false);
  const [sort, setSort] = useState<"name" | "roles">("roles");
  const [limit, setLimit] = useState(PAGE);
  const [city, setCity] = useState("");
  const [sector, setSector] = useState("");

  // Cities by how many startups they have; sectors alphabetically.
  const cities = useMemo(() => {
    const n = new Map<string, number>();
    for (const c of companies) if (c.city) n.set(c.city, (n.get(c.city) ?? 0) + 1);
    return [...n.entries()].sort((a, b) => b[1] - a[1]).map(([x]) => x);
  }, [companies]);
  const sectors = useMemo(
    () => [...new Set(companies.map((c) => c.sector).filter((x): x is string => Boolean(x)))].sort(),
    [companies],
  );

  const shown = useMemo(() => {
    const needle = flat(q);
    const terms = words(q);
    const xs = companies.filter((c) => {
      if (hiringOnly && !c.roles) return false;
      if (city && c.city !== city) return false;
      if (sector && c.sector !== sector) return false;
      if (!needle) return true;
      const name = flat(c.name);
      const hay = `${name} ${flat(c.website ?? "")} ${c.place.toLowerCase().split(/\s*·\s*/).map(flat).join(" ")}`;
      return name.includes(needle) || terms.every((t) => hay.includes(t));
    });
    // Exact and prefix name matches first, so "zepto" finds Zepto before "Zeptonow"-style namesakes.
    const rank = (c: CompanyItem) => {
      const n = flat(c.name);
      return !needle ? 0 : n === needle ? 0 : n.startsWith(needle) ? 1 : 2;
    };
    return [...xs].sort(
      (a, b) =>
        rank(a) - rank(b) ||
        (sort === "roles" ? b.roles - a.roles : 0) ||
        a.name.localeCompare(b.name, "en", { sensitivity: "base" }),
    );
  }, [companies, q, hiringOnly, sort, city, sector]);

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
        <div className="filters-row">
          {cities.length > 1 && (
            <select className="sort" aria-label="City" value={city} onChange={(e) => (setCity(e.target.value), setLimit(PAGE))}>
              <option value="">All cities</option>
              {cities.map((x) => (
                <option key={x} value={x}>
                  {x}
                </option>
              ))}
            </select>
          )}
          {sectors.length > 1 && (
            <select className="sort" aria-label="Sector" value={sector} onChange={(e) => (setSector(e.target.value), setLimit(PAGE))}>
              <option value="">All sectors</option>
              {sectors.map((x) => (
                <option key={x} value={x}>
                  {x}
                </option>
              ))}
            </select>
          )}
          <select className="sort" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value as "name" | "roles")}>
            <option value="roles">Most open roles</option>
            <option value="name">A to Z</option>
          </select>
        </div>
      </div>
      <p className="dir-count">
        {shown.length.toLocaleString("en-IN")} startup{shown.length === 1 ? "" : "s"}
        {(q || city || sector || hiringOnly) && (
          <button
            className="clear"
            onClick={() => {
              setQ("");
              setCity("");
              setSector("");
              setHiringOnly(false);
              setLimit(PAGE);
            }}
          >
            Clear filters
          </button>
        )}
      </p>
      {shown.length === 0 ? (
        <div className="empty">
          <p>
            No startups match{q ? <> &ldquo;{q}&rdquo;</> : ""}
            {hiringOnly || city || sector ? " with these filters" : ""}.
          </p>
          {q.trim().length >= 2 && (
            <p>
              Know it&apos;s a startup in India?{" "}
              <a className="button" href={`/add?company=${encodeURIComponent(q.trim())}`}>
                Add {q.trim()} to startup-intel
              </a>
            </p>
          )}
          <p className="muted small">We build its sourced brief from public sources, usually within a few minutes.</p>
        </div>
      ) : (
        <div className="ctable" role="table" aria-label="Startups">
          <div className="ctable-head" role="row">
            <span role="columnheader">Startup</span>
            <span role="columnheader">City</span>
            <span role="columnheader">Sector</span>
            <span role="columnheader" className="num">Open roles</span>
          </div>
          {shown.slice(0, limit).map((c) => (
            <a key={c.slug} className="ctable-row" role="row" href={`/c/${c.slug}`}>
              <span className="c-name" role="cell">
                <span className={`avatar sm${tint(c.name)}`} aria-hidden>
                  {initials(c.name)}
                </span>
                <span className="c-text">
                  <span className="name">{c.name}</span>
                  {c.website && <span className="site">{c.website}</span>}
                  <span className="c-meta">{[c.city, c.sector].filter(Boolean).join(" · ") || sub(c)}</span>
                </span>
              </span>
              <span className="c-city" role="cell">{c.city || <span className="faint">–</span>}</span>
              <span className="c-sector" role="cell">{c.sector ? <span className="tag-chip">{c.sector}</span> : <span className="faint">–</span>}</span>
              <span className="c-roles num" role="cell">
                {c.roles > 0 ? (
                  <span className="tag-chip hiring">{c.roles}</span>
                ) : (
                  <span className="faint" title={c.synced ? "We read its job board: no open roles" : "Job board not synced"}>
                    {c.synced ? "0" : "–"}
                  </span>
                )}
              </span>
            </a>
          ))}
        </div>
      )}
      {shown.length > limit && (
        <button className="more" onClick={() => setLimit(limit + PAGE * 2)}>
          Show more ({(shown.length - limit).toLocaleString("en-IN")} left)
        </button>
      )}
    </>
  );
}
