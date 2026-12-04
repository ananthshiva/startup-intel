// Company facts from the Bangalore Startup Map's listing, by brief slug.
// Written by discovery/map_profiles.py; server-only.
import data from "./map-profiles.json";

export type MapProfile = {
  map_slug: string;
  stage?: string;
  sector?: string;
  tags?: string[];
  area?: string;
  location?: string;
  founders?: string[];
  founded?: number;
};

const profiles = data as { source: string; retrieved: string; companies: Record<string, MapProfile> };

export const mapRetrieved = profiles.retrieved
  ? new Date(profiles.retrieved).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
  : "";
export const mapProfile = (slug: string): MapProfile | null => profiles.companies[slug] ?? null;
