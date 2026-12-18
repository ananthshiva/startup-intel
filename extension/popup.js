import { interpret, interpretCompanyPage } from "./lib/parse.js";
import { getSettings } from "./lib/settings.js";

const app = document.getElementById("app");
const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
  return el;
};
const link = (href, text, cls) => h("a", { href, target: "_blank", rel: "noopener", class: cls }, text);
const LABEL = { verified: "Verified", reported: "Reported", estimate: "Estimate" };
const FIELD = { what_it_sells: "What it sells", customers: "Who its customers are" };

async function readTab() {
  // ?tab=<id> lets the automated test point the popup at a tab; normally it's the active one.
  const pinned = Number(new URLSearchParams(location.search).get("tab"));
  const tab = pinned ? await chrome.tabs.get(pinned) : (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
  if (!tab?.id || !/^https?:/.test(tab.url || "")) throw new Error("Open a job posting in this tab, then click the extension.");
  const [res] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["extract.js"] });
  if (!res?.result) throw new Error("Couldn't read this page.");
  return res.result;
}

async function lookup(site, job, companyOverride) {
  if (!companyOverride && !job.companies.length && !job.domain) return { needName: true };
  const q = new URLSearchParams();
  for (const c of companyOverride ? [companyOverride] : job.companies.slice(0, 4)) q.append("company", c);
  if (job.domain && !companyOverride) q.set("domain", job.domain);
  if (job.title) q.set("title", job.title);
  const res = await fetch(`${site}/api/lookup?${q}`);
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.error ? `${res.status}: ${body.error}` : `startup-intel answered ${res.status}`);
  return body;
}

// The site's "add a company" page, pre-filled. The reader confirms there.
function addUrl(site, job, company) {
  const q = new URLSearchParams();
  if (company) q.set("company", company);
  if (job.title) q.set("title", job.title);
  if (job.domain) q.set("domain", job.domain);
  if (job.postingUrl) q.set("url", job.postingUrl);
  return `${site}/add?${q}`;
}

function result(data, site, job, company) {
  if (!data) return h("p", { class: "muted" }, "Looking up the company…");
  if (data.needName) return h("p", { class: "muted" }, "Couldn't tell the company from this page. Type it above and press Look up.");
  if (data.error) return h("p", { class: "muted" }, `Couldn't reach startup-intel (${data.error}).`);
  if (!data.found)
    return h("div", { class: "card" },
      h("strong", {}, `${company || "This company"} isn't on startup-intel yet`),
      h("p", { class: "small" }, "Add it and startup-intel will find its website and public job board, build a sourced brief, and look for this role. It usually takes a few minutes."),
      link(addUrl(site, job, company), `Add ${company || "this company"} to startup-intel ↗`, "btn"));
  return h("div", { class: "card" },
    h("strong", {}, data.company.name),
    h("div", { class: "muted small" }, data.jobs_synced === false
      ? `Jobs not synced yet · ${data.headlines} recent headlines`
      : `${data.open_roles} open roles on its public board · ${data.headlines} recent headlines`),
    !data.brief.length && h("p", { class: "small" }, "Its brief is still being built from public sources. Open it to see what's known so far, or build the full profile with your own free AI key."),
    data.brief.map((c) =>
      h("details", {},
        h("summary", {}, h("span", { class: `label ${c.label}` }, LABEL[c.label] ?? c.label), " ", FIELD[c.field] ?? c.field, ": ", c.value),
        c.quote && h("blockquote", {}, `“${c.quote}”`),
        c.source && h("div", { class: "small" }, "Source: ", link(c.source.url, c.source.name)))),
    data.roles.length > 0
      ? h("div", {}, h("h2", {}, "This role on startup-intel"),
          h("ul", {}, data.roles.map((r) => h("li", {}, link(r.url, r.title), r.location ? h("span", { class: "muted" }, ` · ${r.location}`) : null))))
      : job.title && data.jobs_synced !== false && h("p", { class: "muted small" }, "This role isn't on the company's public job board, so it isn't on startup-intel."),
    link(data.brief_url, "Open the full brief ↗", "btn"));
}

// ---- A LinkedIn company page ----------------------------------------------
const FACT_TITLE = { founded: "Founded", team_size: "Team size", headquarters: "Headquarters", industry: "Industry",
  specialties: "Specialties", website: "Website" };
const FACT_ORDER = ["founded", "team_size", "headquarters", "industry", "specialties", "website"];

async function save(site, slug, page) {
  const res = await fetch(`${site}/api/linkedin`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ company_slug: slug, linkedin_url: page.linkedinUrl, name: page.name, facts: page.facts }),
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.error || `startup-intel answered ${res.status}`);
  return body;
}

function companyResult(data, site, page) {
  if (!data) return h("p", { class: "muted" }, "Looking up the company…");
  if (data.needName) return h("p", { class: "muted" }, "Couldn't tell the company's name from this page.");
  if (data.error) return h("p", { class: "muted" }, `Couldn't reach startup-intel (${data.error}).`);
  const job = { title: "", domain: page.domain, postingUrl: null };
  if (!data.found)
    return h("div", { class: "card" },
      h("strong", {}, `${page.name || "This company"} isn't on startup-intel yet`),
      h("p", { class: "small" }, "Add it first. Once its brief exists, open this page again to save these details to it."),
      link(addUrl(site, job, page.name), `Add ${page.name || "this company"} to startup-intel ↗`, "btn"));
  if (!Object.keys(page.facts).length)
    return h("div", { class: "card" }, h("strong", {}, data.company.name), " is on startup-intel. ", link(data.brief_url, "Open its brief ↗"));
  const status = h("p", { class: "small muted" },
    "Saved details show on the brief as Reported, with this LinkedIn page as the source, once startup-intel has checked they match the company.");
  const button = h("button", { type: "button", class: "primary" }, `Save to ${data.company.name}'s brief`);
  button.addEventListener("click", async () => {
    button.disabled = true;
    button.textContent = "Saving…";
    try {
      await save(site, data.company.slug, page);
      button.remove();
      status.className = "small";
      status.textContent = "Saved. startup-intel checks the details and adds them to the brief, usually within a few minutes.";
    } catch (e) {
      button.disabled = false;
      button.textContent = "Try again";
      status.className = "small";
      status.textContent = `Couldn't save: ${e.message}`;
    }
  });
  return h("div", { class: "card" },
    h("strong", {}, data.company.name), h("span", { class: "muted small" }, " is on startup-intel"),
    h("div", {}, button), status, link(data.brief_url, "Open the brief ↗", "small"));
}

function companyMain(site, page) {
  const rows = FACT_ORDER.filter((f) => page.facts[f]).map((f) =>
    h("div", { class: "fact" }, h("dt", {}, FACT_TITLE[f]), h("dd", {}, page.facts[f].value)));
  const slot = h("div", {}, companyResult(null, site, page));
  app.replaceChildren(
    h("div", { class: "muted small" }, "Read from a LinkedIn company page"),
    h("h1", {}, page.name || "Company page"),
    rows.length
      ? h("dl", { class: "facts" }, rows)
      : h("p", { class: "small" }, "No company details on this view. ", link(`${page.linkedinUrl}about/`, "Open the About tab"), " and click the extension again."),
    h("h2", {}, "On startup-intel"),
    slot);
  lookup(site, { companies: page.name ? [page.name] : [], domain: page.domain, title: "" })
    .catch((e) => ({ error: e.message }))
    .then((data) => slot.replaceChildren(companyResult(data, site, page)));
}

async function main() {
  const { site } = await getSettings();
  let raw;
  try {
    raw = await readTab();
  } catch (e) {
    app.replaceChildren(h("p", {}, e.message));
    return;
  }
  const page = interpretCompanyPage(raw);
  if (page) return companyMain(site, page);
  const job = interpret(raw);
  const slot = h("div", {});
  const companyInput = h("input", { type: "text", value: job.company, placeholder: "Company name", "aria-label": "Company" });
  const run = async (override) => {
    const company = override || job.company;
    slot.replaceChildren(result(null, site, job, company));
    let data;
    try {
      data = await lookup(site, job, override);
    } catch (e) {
      data = { error: e.message };
    }
    slot.replaceChildren(result(data, site, job, company));
  };

  app.replaceChildren(...[
    h("div", { class: "muted small" }, `Read from ${job.source}`),
    h("h1", {}, job.title || "Role not found on this page"),
    h("form", { class: "row", onsubmit: (e) => { e.preventDefault(); run(companyInput.value.trim()); } },
      companyInput, h("button", { type: "submit" }, "Look up")),
    h("h2", {}, "Company"),
    slot,
  ].filter(Boolean));
  run();
}

main();
