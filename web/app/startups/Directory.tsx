"use client";

import { useMemo, useState } from "react";

// Compact keys keep the JSON small: name, website, city, sector, jobs/careers URL, job board, found via.
export type DirectoryItem = { n: string; w: string; c: string; s: string; j: string; b: string; f: string };

const PAGE = 60;
const SECTOR: Record<string, string> = { saas: "SaaS", d2c: "D2C", ai: "AI", devtools: "Dev tools", govtech: "Govtech" };
const sector = (s: string) => SECTOR[s] ?? (s ? s[0]!.toUpperCase() + s.slice(1) : "");

export function Directory({ items }: { items: DirectoryItem[] }) {
  const [q, setQ] = useState("");
  const [city, setCity] = useState("");
  const [careersOnly, setCareersOnly] = useState(false);
  const [limit, setLimit] = useState(PAGE);

  const cities = useMemo(() => {
    const n = new Map<string, number>();
    for (const x of items) if (x.c) n.set(x.c, (n.get(x.c) ?? 0) + 1);
    return [...n.entries()].sort((a, b) => b[1] - a[1]).map(([c]) => c);
  }, [items]);

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return items.filter(
      (x) =>
        (!city || x.c === city) &&
        (!careersOnly || x.j) &&
        (!needle || x.n.toLowerCase().includes(needle) || x.w.includes(needle) || x.s.includes(needle)),
    );
  }, [items, q, city, careersOnly]);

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
            placeholder="Search by name, website or sector"
            aria-label="Search startups"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setLimit(PAGE);
            }}
          />
        </label>
        <label className="toggle">
          <input type="checkbox" checked={careersOnly} onChange={(e) => setCareersOnly(e.target.checked)} />
          Has a careers page
        </label>
        <select className="sort" aria-label="City" value={city} onChange={(e) => setCity(e.target.value)}>
          <option value="">All cities</option>
          {cities.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>
      <p className="dir-count">
        {shown.length.toLocaleString("en-IN")} startup{shown.length === 1 ? "" : "s"}
      </p>
      {shown.length === 0 ? (
        <p className="empty">No startups match.</p>
      ) : (
        <ul className="directory">
          {shown.slice(0, limit).map((x) => (
            <li key={x.w}>
              <div className="dir-main">
                <a className="name" href={`https://${x.w}`} target="_blank" rel="noopener noreferrer">
                  {x.n}
                </a>
                <span className="dir-meta">{[x.c, sector(x.s)].filter(Boolean).join(" · ") || x.w}</span>
                {x.f && <span className="dir-src">Found via {x.f}</span>}
              </div>
              {x.j ? (
                <a className="dir-jobs" href={x.j} target="_blank" rel="noopener noreferrer">
                  {x.b ? `Jobs on ${x.b}` : "Careers page"}
                </a>
              ) : (
                <span className="dir-jobs none">No careers page found</span>
              )}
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
