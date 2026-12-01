// Advice is built from fixed templates and the posting's own skill names.
// Nothing here describes the reader; every line is conditional on what they
// actually have, so it can never invent experience.

import type { Analysis, Skill } from "@/lib/db";

const list = (xs: string[], joiner = "or") =>
  xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} ${joiner} ${xs[xs.length - 1]}`;

const names = (skills: Skill[], cats: string[], importance?: Skill["importance"], max = 5) =>
  skills
    .filter((s) => cats.includes(s.category) && (!importance || s.importance === importance))
    .slice(0, max)
    .map((s) => s.name);

export function highlights(a: Analysis): string[] {
  const out: string[] = [];
  const tech = names(a.skills, ["technical", "tool"], "required");
  if (tech.length) out.push(`Work or projects where you used ${list(tech)}, if you have them.`);
  if (a.skills.some((s) => s.category === "analytical"))
    out.push("Examples where your analysis informed a decision or changed a process.");
  const people = names(a.skills, ["communication", "leadership"]);
  if (people.length) out.push(`Times you showed ${list(people, "and").toLowerCase()}, with who was involved.`);
  const domain = names(a.skills, ["domain"]);
  if (domain.length) out.push(`Any experience related to ${list(domain)}.`);
  const resp = a.responsibilities.slice(0, 2).map((r) => r.text.replace(/\.$/, "").toLowerCase());
  if (resp.length) out.push(`Past work similar to what the role involves: ${list(resp, "and")}.`);
  out.push("Measurable results from past work, only where you can back them up.");
  return out;
}

export function resumeTips(a: Analysis): string[] {
  const out: string[] = [];
  const required = a.skills.filter((s) => s.importance === "required").map((s) => s.name);
  if (required.length)
    out.push(`Move the skills this role asks for that you genuinely have (${list(required.slice(0, 4), "and")}) higher up.`);
  const SIDE: Record<string, string> = {
    technical: "technical", tool: "hands-on tool", analytical: "analytical", communication: "communication",
    leadership: "leadership", domain: "industry",
  };
  const top = a.skills[0]?.category;
  if (top && SIDE[top])
    out.push(`Reword an existing project to bring out its ${SIDE[top]} side, without changing what you actually did.`);
  out.push("Add numbers to outcomes only where you can substantiate them.");
  const preferred = a.skills.filter((s) => s.importance === "preferred").map((s) => s.name);
  if (preferred.length) {
    const it = preferred.length === 1 ? "it" : "them";
    out.push(`The posting lists ${list(preferred.slice(0, 4))} as a plus. If you've used ${it}, say where; if not, leave ${it} out.`);
  }
  out.push("Don't add skills you don't have. If one that matters is missing, a small project is an honest way to close the gap.");
  return out;
}
