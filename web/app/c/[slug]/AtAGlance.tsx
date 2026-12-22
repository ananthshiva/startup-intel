// The company's key facts in one list, like a startup directory's profile card:
// sector, tags, area, headquarters, founded, size, industry, specialties,
// investors and founders. Only rows we have data for are shown. Each row
// carries its label; facts from our own sources (the company's site, Wikidata,
// Wikipedia) come first, then the company's LinkedIn page (saved by a reader
// with the extension) and the Bangalore Startup Map's listing, both Reported. Founder and investor names open a
// web search for that name with the company's, built here from the names.

import type { Claim } from "@/lib/db";
import type { MapProfile } from "@/lib/map-profiles";
import { Label } from "../../Label";
import { decodeCin } from "@/lib/cin";

type L = Claim["label"];
type Row = { title: string; label: L; source: string; value: React.ReactNode };

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

export const searchUrl = (q: string) => `https://www.google.com/search?q=${encodeURIComponent(q)}`;

const LABEL_ORDER: L[] = ["verified", "reported", "estimate", "unavailable"];

function People({ names, company }: { names: string[]; company: string }) {
  return (
    <span className="people">
      {names.map((n) => (
        <a key={n} href={searchUrl(`${n} ${company}`)} rel="nofollow noopener" target="_blank" title={`Search the web for ${n} ${company}`}>
          {n} ↗
        </a>
      ))}
    </span>
  );
}

export default function AtAGlance({
  company,
  claims,
  sector,
  map,
  mapRetrieved,
}: {
  company: string;
  claims: Claim[];
  sector: string;
  map: MapProfile | null;
  mapRetrieved: string;
}) {
  const f = (...fields: string[]) =>
    claims
      .filter((c) => fields.includes(c.field) && c.label !== "unavailable" && c.value)
      .sort((a, b) => LABEL_ORDER.indexOf(a.label) - LABEL_ORDER.indexOf(b.label));
  const linkedin = (c: Claim) =>
    `its LinkedIn page (${c.sources?.url ?? "linkedin.com"}), saved ${new Date(c.sources?.retrieved_at ?? c.created_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}`;
  const ours = (c: Claim) => (c.extraction_method === "extension:linkedin" ? linkedin(c) : c.sources?.source_name ?? "our sources");
  const mapSrc = `Bangalore Startup Map${mapRetrieved ? `, retrieved ${mapRetrieved}` : ""}`;
  const rows: Row[] = [];

  // A company winding down or changing course, from a headline (data/researched_facts.csv).
  const status = f("status")[0];
  if (status) {
    const when = status.sources?.published_at
      ? new Date(status.sources.published_at).toLocaleDateString("en-IN", { month: "short", year: "numeric" })
      : "";
    const text = status.value!.charAt(0).toUpperCase() + status.value!.slice(1);
    rows.push({ title: "Status", label: status.label, source: ours(status), value: when ? `${text} (${when})` : text });
  }

  if (map?.sector) rows.push({ title: "Sector", label: "reported", source: mapSrc, value: map.sector });
  else if (sector) rows.push({ title: "Sector", label: "estimate", source: "our own grouping of the startup list", value: sector });
  if (map?.tags?.length) rows.push({ title: "Tags", label: "reported", source: mapSrc, value: map.tags.join(", ") });
  if (map?.area) rows.push({ title: "Area", label: "reported", source: mapSrc, value: map.area });
  if (map?.location) rows.push({ title: "Location", label: "reported", source: mapSrc, value: map.location });
  else {
    const hq = f("ws_hq", "li_headquarters")[0];
    if (hq) rows.push({ title: "Headquarters", label: hq.label, source: ours(hq), value: hq.value });
  }
  const li = (title: string, field: string) => {
    const c = f(field)[0];
    if (c) rows.push({ title, label: c.label, source: linkedin(c), value: c.value });
  };
  li("Industry", "li_industry");

  const founded = f("founded", "ld_founded", "wd_founded", "wp_founded", "news_founded", "ws_founded", "li_founded")[0];
  if (founded) rows.push({ title: "Founded", label: founded.label, source: ours(founded), value: founded.value });
  else if (map?.founded) rows.push({ title: "Founded", label: "reported", source: mapSrc, value: String(map.founded) });

  const size = f("team_size", "ld_employees", "wd_employees", "wp_employees", "ws_team_size", "li_team_size")[0];
  if (size) rows.push({ title: "Team size", label: size.label, source: ours(size), value: size.value });
  li("Specialties", "li_specialties");

  // Funding totals as LinkedIn or Crunchbase search results state them; rounds from news are in Funding below.
  const total = f("ws_total_funding")[0];
  const last = f("ws_last_round")[0];
  if (total || last)
    rows.push({
      title: "Funding",
      label: "reported",
      source: ours((total ?? last)!),
      value: [total && `${total.value} in total`, last && `last round ${last.value}`].filter(Boolean).join(", "),
    });

  // Investors named by the company or Wikidata, one per name.
  const investors = new Map<string, { name: string; label: L }>();
  for (const c of f("investors", "wd_investor")) if (!investors.has(norm(c.value!))) investors.set(norm(c.value!), { name: c.value!, label: c.label });
  if (investors.size) {
    const best = [...investors.values()].some((i) => i.label === "verified") ? "verified" : "reported";
    rows.push({
      title: "Investors",
      label: best,
      source: "the company's site and Wikidata",
      value: <People names={[...investors.values()].map((i) => i.name)} company={company} />,
    });
  }

  // Founders from our sources first, then any more the map lists.
  const founders = new Map<string, { name: string; label: L }>();
  for (const c of f("founders", "ld_founder", "wd_founder", "wp_founder", "news_founder")) if (!founders.has(norm(c.value!))) founders.set(norm(c.value!), { name: c.value!, label: c.label });
  const fromMap = (map?.founders ?? []).filter((n) => !founders.has(norm(n)));
  for (const n of fromMap) founders.set(norm(n), { name: n, label: "reported" });
  if (founders.size) {
    const all = [...founders.values()];
    const best = all.some((p) => p.label === "verified") ? "verified" : "reported";
    const onlyMap = fromMap.length === all.length;
    rows.push({
      title: "Founders",
      label: best,
      source: onlyMap ? mapSrc : fromMap.length ? "the company's site, Wikidata, news articles and the Bangalore Startup Map" : "the company's site, Wikidata and news articles",
      value: <People names={all.map((p) => p.name)} company={company} />,
    });
  }

  // The registered company behind the brand: the legal name and CIN the site prints
  // (Indian companies must), and what the CIN itself encodes.
  const legal = f("legal_name")[0] ?? f("ld_legal_name")[0];
  const cinClaim = f("cin")[0];
  const cin = cinClaim ? decodeCin(cinClaim.value!) : null;
  if (legal || cin) {
    const src = legal ?? cinClaim!;
    rows.push({
      title: "Legal entity",
      label: src.label,
      source: `${ours(src)}${src.sources?.url ? ` (${src.sources.url})` : ""}`,
      value: (
        <>
          {legal?.value ?? "Name not stated"}
          {cin && (
            <span className="muted small">
              {" "}
              · CIN {cin.cin}: {cin.kind.toLowerCase()}, {cin.listed ? "listed" : "unlisted"}, registered in {cin.state} in {cin.year}
            </span>
          )}
        </>
      ),
    });
  }

  // Profile pages the company links to from its own site (we link, never read them).
  const PROFILE_NAMES: [RegExp, string][] = [
    [/linkedin\.com/, "LinkedIn"], [/(twitter|x)\.com/, "X"], [/crunchbase\.com/, "Crunchbase"],
    [/github\.com/, "GitHub"], [/play\.google\.com/, "Google Play"], [/apps\.apple\.com/, "App Store"],
  ];
  const profiles = f("profile_link")
    .map((c) => ({ url: c.value!, name: PROFILE_NAMES.find(([re]) => re.test(c.value!))?.[1] }))
    .filter((p): p is { url: string; name: string } => Boolean(p.name) && /^https?:\/\//.test(p.url));
  if (profiles.length) {
    rows.push({
      title: "Elsewhere",
      label: "verified",
      source: "links on the company's own site",
      value: (
        <span className="people">
          {profiles.map((p) => (
            <a key={p.url} href={p.url} rel="nofollow noopener" target="_blank">
              {p.name} ↗
            </a>
          ))}
        </span>
      ),
    });
  }

  const liUrl = claims.find((c) => c.extraction_method === "extension:linkedin" && c.field !== "li_website")?.sources?.url;

  if (!rows.length) return null;
  return (
    <section id="glance" className="glance">
      <h2>At a glance</h2>
      <dl>
        {rows.map((r) => (
          <div key={r.title} className="glance-row">
            <dt>{r.title}</dt>
            <dd>
              <span className="glance-value">{r.value}</span>
              <span title={`Source: ${r.source}`}>
                <Label label={r.label} />
              </span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="muted small">
        Hover a label for its source. Names open a web search in a new tab.
        {liUrl && (
          <>
            {" "}
            Some details (hover to see which) were saved from{" "}
            <a href={liUrl} rel="nofollow noopener" target="_blank">
              its LinkedIn page ↗
            </a>{" "}
            by a reader using the startup-intel extension.
          </>
        )}
        {map && (
          <>
            {" "}
            Stage, tags, area and location are from{" "}
            <a href={`https://www.bangalorestartupmap.com/company/${map.map_slug}`} rel="nofollow noopener" target="_blank">
              its Bangalore Startup Map listing ↗
            </a>
            .
          </>
        )}
      </p>
    </section>
  );
}
