// Stage, size, funding, investors and founders. Every line shows where it
// came from; "Unavailable" when nothing was found. Stage is the only derived
// item, and it is labelled Estimate with its method.

import type { Claim } from "@/lib/db";
import { Label } from "../../Label";

const fmt = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleDateString("en-IN", { month: "short", year: "numeric" }) : null;

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

function Src({ c }: { c: Claim }) {
  if (!c.sources) return null;
  const when = fmt(c.sources.published_at) ?? `retrieved ${fmt(c.sources.retrieved_at)}`;
  return (
    <details className="src">
      <summary>
        {c.sources.source_name}, {when}
      </summary>
      {c.quote && <blockquote>&ldquo;{c.quote}&rdquo;</blockquote>}
      <a href={c.sources.url} rel="nofollow noopener" target="_blank">
        {c.sources.url}
      </a>
    </details>
  );
}

function Unavailable({ what }: { what: string }) {
  return (
    <p>
      <Label label="unavailable" /> <span className="muted">{what}</span>
    </p>
  );
}

function Facts({ items }: { items: Claim[] }) {
  return (
    <ul className="claims">
      {items.map((c, i) => (
        <li key={i} className="claim">
          <Label label={c.label} /> {c.value}
          <Src c={c} />
        </li>
      ))}
    </ul>
  );
}

const roundDate = (c: Claim) => c.sources?.published_at ?? c.created_at;

export default function FundingAndFounders({ claims }: { claims: Claim[] }) {
  const f = (field: string) => claims.filter((c) => c.field === field && c.label !== "unavailable" && c.value);

  // Funding rounds: one round is reported by many outlets with different
  // wording ("$900m", "$900 Mn", "₹8,550 crore"). Group headlines from the
  // same month that name the same investors (or none) into one round, and
  // show the most detailed headline as its representative.
  const rounds = f("funding_round");
  const month = (c: Claim) => roundDate(c).slice(0, 7);
  const investorsOf = (c: Claim) => norm(c.value!.split(" · ")[1] ?? "");
  const detail = (c: Claim) =>
    (/^(Pre-seed|Seed|Pre-Series A|Series [A-H]|Pre-IPO|Debt|Bridge)/.test(c.value!) ? 2 : 0) +
    (/\d/.test(c.value!.split(" · ")[0]) ? 1 : 0);
  const buckets = new Map<string, Claim[]>();
  for (const c of rounds.filter((c) => !/^(In talks|IPO):/.test(c.value!))) {
    const key = `${month(c)}|${investorsOf(c)}`;
    buckets.set(key, [...(buckets.get(key) ?? []), c]);
  }
  // Headlines naming no investor join a same-month round that names one.
  for (const [key, cs] of [...buckets]) {
    const [m, inv] = key.split("|");
    if (inv) continue;
    const target = [...buckets.keys()].find((k) => k.startsWith(m + "|") && k !== key);
    if (target) {
      buckets.set(target, [...buckets.get(target)!, ...cs]);
      buckets.delete(key);
    }
  }
  const raised = [...buckets.values()]
    .map((cs) => [...cs].sort((a, b) => detail(b) - detail(a) || roundDate(a).localeCompare(roundDate(b))))
    .sort((a, b) => roundDate(b[0]).localeCompare(roundDate(a[0])));
  const firstReported = (g: Claim[]) => g.map(roundDate).sort()[0];

  // Plans and talks are reported again and again; show one line per kind.
  const planClaims = (prefix: string) =>
    rounds.filter((c) => c.value!.startsWith(prefix)).sort((a, b) => roundDate(b).localeCompare(roundDate(a)));
  const plans = [
    { kind: "IPO", items: planClaims("IPO:") },
    { kind: "talks", items: planClaims("In talks:") },
  ].filter((p) => p.items.length);
  // Distinct amounts as written in headlines, e.g. "$600 million, ₹6,000 cr".
  const amounts = (cs: Claim[]) => {
    const seen = new Map<string, string>();
    for (const c of cs) {
      const m = c.value!.replace(/^(IPO|In talks):\s*/, "").split(" · ")[0].replace(/^IPO\s*/, "").trim();
      if (m && !seen.has(m.toLowerCase())) seen.set(m.toLowerCase(), m);
    }
    const xs = [...seen.values()].slice(0, 3);
    return xs.length ? "amounts reported include " + xs.join(", ") : "";
  };

  // Stage: listed (Wikidata) > latest named round in a headline. Labelled Estimate.
  const listed = f("wd_listed");
  const ROUND = /^(Pre-seed|Seed|Pre-Series A|Series [A-H]|Pre-IPO|Debt|Bridge)/;
  const named = raised.find((g) => ROUND.test(g[0].value!));

  // Investors from every source, deduplicated by name; keep the strongest label.
  const inv = new Map<string, { name: string; label: Claim["label"]; claim: Claim }>();
  const addInv = (name: string, c: Claim) => {
    const k = norm(name);
    const cur = inv.get(k);
    if (!cur || (cur.label !== "verified" && c.label === "verified")) inv.set(k, { name, label: c.label, claim: c });
  };
  f("investors").forEach((c) => addInv(c.value!, c));
  f("wd_investor").forEach((c) => addInv(c.value!, c));
  raised.forEach((g) => {
    const m = g[0].value!.split(" · ")[1];
    m?.split(", ").forEach((n) => addInv(n, g[0]));
  });

  // Founders: company site (Verified) and Wikidata (Reported), merged by name.
  const founders = new Map<string, { name: string; claims: Claim[] }>();
  [...f("founders"), ...f("wd_founder")].forEach((c) => {
    const k = norm(c.value!);
    founders.set(k, { name: founders.get(k)?.name ?? c.value!, claims: [...(founders.get(k)?.claims ?? []), c] });
  });
  const ventures = f("founder_venture");

  const founded = [...f("founded"), ...f("wd_founded")];
  const size = [...f("team_size"), ...f("wd_employees")];
  const offices = [...f("offices"), ...f("wd_hq")];

  return (
    <section id="funding">
      <h2>Funding and founders</h2>

      <h3>Stage</h3>
      {listed.length ? (
        <Facts items={listed} />
      ) : plans.some((p) => p.kind === "IPO") ? (
        <ul className="claims">
          <li className="claim">
            <Label label="estimate" /> Late stage, preparing for an IPO
            <div className="muted small">Derived from IPO headlines; see IPO plans below.</div>
          </li>
        </ul>
      ) : named ? (
        <ul className="claims">
          <li className="claim">
            <Label label="estimate" /> Latest reported round: {named[0].value!.match(ROUND)![0]}, {fmt(roundDate(named[0]))}
            <div className="muted small">Derived from the most recent funding headline that names a round.</div>
          </li>
        </ul>
      ) : (
        <Unavailable what="No headline or record names a funding stage." />
      )}

      <h3>Founded</h3>
      {founded.length ? <Facts items={founded} /> : <Unavailable what="No founding year found." />}

      <h3>Size</h3>
      {size.length ? <Facts items={size} /> : <Unavailable what="The company doesn't state its size, and no public record was found." />}

      {offices.length > 0 && (
        <>
          <h3>Offices</h3>
          <Facts items={offices} />
        </>
      )}

      <h3>Funding rounds</h3>
      {raised.length ? (
        <ul className="claims">
          {raised.map((g) => (
            <li key={g[0].value} className="claim">
              <Label label="reported" /> {g[0].value}
              <span className="muted small">
                {" "}
                · first reported {fmt(firstReported(g))}
                {g.length > 1 ? ` · ${g.length} headlines` : ""}
              </span>
              <Src c={g[0]} />
            </li>
          ))}
        </ul>
      ) : (
        <Unavailable what="No funding round found in recent headlines (last 6 months)." />
      )}
      {plans.map(({ kind, items }) => (
        <div key={kind}>
          <h3>{kind === "IPO" ? "IPO plans" : "Reported talks"}</h3>
          <ul className="claims">
            <li className="claim">
              <Label label="reported" /> {kind === "IPO" ? "Preparing for an IPO" : "Reportedly in talks to raise"}
              {amounts(items) && <> ({amounts(items)})</>}
              <span className="muted small">
                {" "}
                · {items.length} headline{items.length > 1 ? "s" : ""}, latest {fmt(roundDate(items[0]))}
              </span>
              <Src c={items[0]} />
            </li>
          </ul>
        </div>
      ))}
      <p className="muted small">From news headlines only; the amount and investors must appear in the headline itself.</p>

      <h3>Investors</h3>
      {inv.size ? (
        <ul className="claims">
          {[...inv.values()].map((i) => (
            <li key={i.name} className="claim">
              <Label label={i.label} /> {i.name}
              <Src c={i.claim} />
            </li>
          ))}
        </ul>
      ) : (
        <Unavailable what="No investors named on the company's site, in Wikidata or in recent headlines." />
      )}

      <h3>Founders</h3>
      {founders.size ? (
        <ul className="claims">
          {[...founders.values()].map((p) => {
            const best = p.claims.find((c) => c.label === "verified") ?? p.claims[0];
            const theirs = ventures.filter((v) => v.value!.startsWith(p.name + " also founded"));
            return (
              <li key={p.name} className="claim">
                <Label label={best.label} /> <strong>{p.name}</strong>
                {p.claims.map((c, i) => (
                  <Src key={i} c={c} />
                ))}
                {theirs.length > 0 && (
                  <ul className="claims nested">
                    {theirs.map((v, i) => (
                      <li key={i} className="claim">
                        <Label label="reported" /> {v.value!.replace(p.name + " also founded ", "Also founded ")}
                        <Src c={v} />
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <Unavailable what="No founders named on the company's site or in Wikidata." />
      )}
      <p className="muted small">
        Past companies are shown only when Wikidata links the founder from this company&apos;s own entry, so a person
        with the same name can&apos;t be mixed up. No other track record is implied.
      </p>
    </section>
  );
}
