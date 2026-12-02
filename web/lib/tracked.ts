// Every tracked startup, from web/lib/directory.json (written by discovery/to_site.py
// from data/startups_india.csv). Gives each brief its city, sector and careers page,
// and lets a brief page render before the fetchers have reached that company.
// Server-only: client components import lib/directory-item instead.
import directory from "./directory.json";
import { sectorName, type DirectoryItem } from "./directory-item";

export { sectorName, type DirectoryItem };
export const tracked = directory as DirectoryItem[];
export const bySlug = new Map(tracked.map((x) => [x.l, x]));

// Database companies plus tracked startups the fetchers haven't added yet, so a
// lookup by name or domain finds every startup that has a brief page.
export function withTracked<T extends { slug: string; name: string; website: string | null }>(
  companies: T[],
): (T | { slug: string; name: string; website: string | null; tracked: true })[] {
  const seen = new Set(companies.map((c) => c.slug));
  const extra = tracked.filter((d) => !seen.has(d.l)).map((d) => ({ slug: d.l, name: d.n, website: d.w || null, tracked: true as const }));
  return [...companies, ...extra];
}
