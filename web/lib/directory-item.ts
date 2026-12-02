// Shared by server and client code; no data here, so the client bundle stays small.

// Compact keys keep web/lib/directory.json small: brief slug, name, website, city,
// sector, careers URL, job board name, found via, and 1 if its jobs are synced.
export type DirectoryItem = { l: string; n: string; w: string; c: string; s: string; j: string; b: string; f: string; y: number };

const SECTOR: Record<string, string> = { saas: "SaaS", d2c: "D2C", ai: "AI", devtools: "Dev tools", govtech: "Govtech" };
export const sectorName = (s: string) => SECTOR[s] ?? (s ? s[0]!.toUpperCase() + s.slice(1) : "");
