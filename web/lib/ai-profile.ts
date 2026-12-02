import type { Claim } from "./db";

export const PROFILE_FIELDS = ["what_it_sells", "customers", "products", "named_customers", "founders", "founded",
  "team_size", "investors", "offices"];

/** True if an AI profile (ours or a visitor's) was saved in the last `days` days. */
export function hasRecentAiProfile(claims: Claim[], days = 7): boolean {
  const since = Date.now() - days * 86400_000;
  return claims.some(
    (c) => PROFILE_FIELDS.includes(c.field) && c.extraction_method.startsWith("llm:") && Date.parse(c.created_at) > since,
  );
}

/** "gemini-2.5-flash", and whether a visitor's own key ran it, from an extraction method or model name. */
export function describeModel(method: string): { model: string; visitor: boolean } {
  const m = method.replace(/\+headline$/, "");
  return { model: m.replace(/^llm:/, "").replace(/:visitor-key$/, ""), visitor: m.endsWith(":visitor-key") };
}
