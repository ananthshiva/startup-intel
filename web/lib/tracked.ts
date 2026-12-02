// Every tracked startup, from web/lib/directory.json (written by discovery/to_site.py
// from data/startups_india.csv). Gives each brief its city, sector and careers page,
// and lets a brief page render before the fetchers have reached that company.
// Server-only: client components import lib/directory-item instead.
import directory from "./directory.json";
import { sectorName, type DirectoryItem } from "./directory-item";

export { sectorName, type DirectoryItem };
export const tracked = directory as DirectoryItem[];
export const bySlug = new Map(tracked.map((x) => [x.l, x]));
