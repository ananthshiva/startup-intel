"use client";

import { useMemo, useState } from "react";
import { sectorName as sector, type DirectoryItem } from "@/lib/directory-item";

const PAGE = 60;

export function Directory({ items }: { items: DirectoryItem[] }) {
  const [q, setQ] = useState("");
  const [city, setCity] = useState("");
  const [sectorF, setSectorF] = useState("");
  const [careersOnly, setCareersOnly] = useState(false);
  const [limit, setLimit] = useState(PAGE);

  const cities = useMemo(() => {
    const n = new Map<string, number>();
    for (const x of items) if (x.c) n.set(x.c, (n.get(x.c) ?? 0) + 1);
    return [...n.entries()].sort((a, b) => b[1] - a[1]).map(([c]) => c);
  }, [items]);

  const sectors = useMemo(
    () => [...new Set(items.map((x) => x.s).filter(Boolean))].sort((a, b) => sector(a).localeCompare(sector(b))),
    [items],
  );

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return items.filter(
      (x) =>
        (!city || x.c === city) &&
        (!sectorF || x.s === sectorF) &&
        (!careersOnly || x.j) &&
        (!needle || x.n.toLowerCase().includes(needle) || x.w.includes(needle) || x.s.includes(needle)),
    );
  }, [items, q, city, sectorF, careersOnly]);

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
        <select className="sort" aria-label="Sector" value={sectorF} onChange={(e) => (setSectorF(e.target.value), setLimit(PAGE))}>
          <option value="">All sectors</option>
          {sectors.map((s) => (
            <option key={s} value={s}>
              {sector(s)}
            </option>
          ))}
        </select>
        <select className="sort" aria-label="City" value={city} onChange={(e) => (setCity(e.target.value), setLimit(PAGE))}>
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
            <li key={x.l}>
              <div className="dir-main">
                <a className="name" href={`/c/${x.l}`}>
                  {x.n}
                </a>
                <span className="dir-meta">
                  {[x.c, sector(x.s)].filter(Boolean).join(" · ")}
                  {x.c || x.s ? " · " : ""}
                  <a href={`https://${x.w}`} target="_blank" rel="noopener noreferrer">
                    {x.w}
                  </a>
                </span>
                {x.f && <span className="dir-src">Found via {x.f}</span>}
              </div>
              {x.j ? (
                <a className="dir-jobs" href={x.j} target="_blank" rel="noopener noreferrer">
                  {x.y ? "Open roles synced" : x.b ? `Jobs on ${x.b}` : "Careers page"}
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
