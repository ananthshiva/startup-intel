import { interpret, extractSkills, extractResponsibilities, experience, highlights, matchSkill } from "./lib/parse.js";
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

function briefCard(data, site) {
  if (!data) return h("p", { class: "muted" }, "Looking up the company…");
  if (data.needName) return h("p", { class: "muted" }, "Couldn't tell the company from this page. Type it above and press Look up.");
  if (data.error) return h("p", { class: "muted" }, `Couldn't reach startup-intel (${data.error}).`);
  if (!data.found)
    return h("div", {},
      h("p", {}, "This company isn't in startup-intel yet, so there's no sourced brief. The role insight below still works."),
      link(site, "Browse covered companies ↗"));
  return h("div", { class: "card" },
    h("strong", {}, data.company.name),
    h("div", { class: "muted small" }, `${data.open_roles} open roles on its public board · ${data.headlines} recent headlines`),
    data.brief.map((c) =>
      h("details", {},
        h("summary", {}, h("span", { class: `label ${c.label}` }, LABEL[c.label] ?? c.label), " ", FIELD[c.field] ?? c.field, ": ", c.value),
        c.quote && h("blockquote", {}, `“${c.quote}”`),
        c.source && h("div", { class: "small" }, "Source: ", link(c.source.url, c.source.name)))),
    data.roles.length > 0 && h("div", {}, h("h2", {}, "This role on startup-intel"),
      h("ul", {}, data.roles.map((r) => h("li", {}, link(r.url, r.title), r.location ? h("span", { class: "muted" }, ` · ${r.location}`) : null,
        r.analysed ? h("span", { class: "muted small" }, " · analysed") : null)))),
    link(data.brief_url, "Open the full brief ↗", "btn"));
}

function skillsSection(skills, resume) {
  if (!skills.length) return h("p", { class: "muted" }, "No skills we recognise in the posting text.");
  const chip = (s) => {
    const m = resume ? matchSkill(s, resume.text) : null;
    const cls = ["chip", s.importance === "preferred" && "pref", m && (m.found ? "have" : "miss")].filter(Boolean).join(" ");
    const tip = `From the posting: “${s.quote}”` + (m ? (m.found ? `\nIn your resume: “${m.line}”` : "\nNot found in your resume") : "");
    return h("span", { class: cls, title: tip }, s.name);
  };
  const req = skills.filter((s) => s.importance === "required");
  const pref = skills.filter((s) => s.importance === "preferred");
  const have = resume ? skills.filter((s) => matchSkill(s, resume.text).found).length : 0;
  return h("div", {},
    req.length > 0 && h("div", { class: "chips" }, req.map(chip)),
    pref.length > 0 && h("div", {}, h("div", { class: "muted small", style: "margin:8px 0 4px" }, "Nice to have"), h("div", { class: "chips" }, pref.map(chip))),
    h("p", { class: "muted small" }, resume
      ? `Your resume mentions ${have} of ${skills.length}. Green: found, red: not found. Hover a skill for the lines it came from.`
      : "Hover a skill to see the line of the posting it came from. Add your resume in Settings to see which you have."));
}

async function main() {
  const { site, resume } = await getSettings();
  let raw;
  try {
    raw = await readTab();
  } catch (e) {
    app.replaceChildren(h("p", {}, e.message));
    return;
  }
  const job = interpret(raw);
  const skills = extractSkills(job.description, job.listed);
  const resp = extractResponsibilities(job.description);
  const exp = experience(job.description);

  const briefSlot = h("div", {}, briefCard(null, site));
  const companyInput = h("input", { type: "text", value: job.company, placeholder: "Company name", "aria-label": "Company" });
  const relookup = async (override) => {
    briefSlot.replaceChildren(briefCard(null, site));
    let data;
    try {
      data = await lookup(site, job, override);
    } catch (e) {
      data = { error: e.message };
    }
    briefSlot.replaceChildren(briefCard(data, site));
  };

  app.replaceChildren(...[
    h("div", { class: "muted small" }, `Read from ${job.source}`),
    h("h1", {}, job.title || "Role not found on this page"),
    !job.isJob && h("p", { class: "muted small" }, "This doesn't look like a single job posting. Open one posting and try again."),
    h("form", { class: "row", onsubmit: (e) => { e.preventDefault(); relookup(companyInput.value.trim()); } },
      companyInput, h("button", { type: "submit" }, "Look up")),
    h("h2", {}, "Company brief"),
    briefSlot,
    h("h2", {}, "Skills asked for"),
    skillsSection(skills, resume),
    exp && h("p", { class: "small" }, h("span", { class: "muted" }, "Experience: "), `“${exp}”`),
    h("h2", {}, "What to highlight"),
    h("ul", {}, highlights(skills, resp).map((t) => h("li", {}, t))),
    h("p", { class: "muted small" }, "Only point to things you have actually done. Nothing here describes you; it's built from the posting."),
  ].filter(Boolean));
  relookup();
}

main();
