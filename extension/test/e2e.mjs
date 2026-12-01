// Loads the unpacked extension in Chromium, opens each fixture as if it were
// the real site, runs the popup against it, and checks what the popup shows
// and what it sent. Run: node extension/test/e2e.mjs [screenshot-dir]
import { createRequire } from "node:module";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";

// require() so a globally installed Playwright is found too.
const { chromium } = createRequire(import.meta.url)("playwright");

const here = path.dirname(fileURLToPath(import.meta.url));
// activeTab is only granted by a real click on the toolbar button, which a
// test can't make. So the test loads a copy whose manifest also has host
// access; the shipped manifest keeps activeTab only.
const ext = fs.mkdtempSync(path.join(os.tmpdir(), "si-ext-src-"));
fs.cpSync(path.resolve(here, ".."), ext, { recursive: true, filter: (p) => !p.includes(`${path.sep}test`) });
const manifest = JSON.parse(fs.readFileSync(path.join(ext, "manifest.json"), "utf8"));
manifest.host_permissions = ["<all_urls>"];
manifest.permissions.push("tabs");
fs.writeFileSync(path.join(ext, "manifest.json"), JSON.stringify(manifest));
const shots = process.argv[2];

// A stand-in for the site's /api/lookup that knows one company.
const seen = [];
const server = http.createServer((req, res) => {
  const u = new URL(req.url, "http://x");
  seen.push(Object.fromEntries([...u.searchParams.keys()].map((k) => [k, u.searchParams.getAll(k)])));
  const names = u.searchParams.getAll("company").map((s) => s.toLowerCase());
  const body = names.includes("acmepay")
    ? { found: true, company: { name: "Acmepay", slug: "acmepay" }, brief_url: "http://127.0.0.1/c/acmepay", open_roles: 12, headlines: 4,
        brief: [{ field: "what_it_sells", value: "Payment gateway and business banking for Indian companies", label: "verified",
          quote: "Acmepay offers a payment gateway and business banking", source: { name: "acmepay.com", url: "https://acmepay.com/about" } }],
        roles: [{ title: "Backend Engineer", location: "Bengaluru", analysed: true, url: "http://127.0.0.1/c/acmepay/jobs/7" }] }
    : { found: false };
  res.writeHead(200, { "content-type": "application/json", "access-control-allow-origin": "*" });
  res.end(JSON.stringify(body));
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const site = `http://127.0.0.1:${server.address().port}`;

const PAGES = {
  "https://www.linkedin.com/jobs/view/4100000001/": "linkedin.html",
  "https://www.linkedin.com/jobs/search/?currentJobId=4100000002": "linkedin-renamed.html",
  "https://www.linkedin.com/jobs/search?keywords=backend%20engineer&location=Bengaluru": "linkedin-guest.html",
  "https://www.naukri.com/job-listings-data-analyst-zestmoney-bengaluru-2-to-4-years-011225000123": "naukri.html",
  "https://careers.grocerly.in/jobs/product-designer": "careers-jsonld.html",
  "https://kitekart.com/careers/senior-frontend-engineer": "careers-plain.html",
};

const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "si-ext-")), {
  channel: "chromium",
  headless: true,
  args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`],
  viewport: { width: 420, height: 900 },
  deviceScaleFactor: 2,
});
for (const [url, file] of Object.entries(PAGES))
  await ctx.route(url, (r) => r.fulfill({ contentType: "text/html", body: fs.readFileSync(path.join(here, "fixtures", file), "utf8") }));

const id = await findId();
async function findId() {
  const p = await ctx.newPage();
  await p.goto("chrome://extensions");
  const ids = await p.evaluate(() =>
    [...document.querySelector("extensions-manager").shadowRoot.querySelector("extensions-item-list").shadowRoot.querySelectorAll("extensions-item")].map((e) => e.id));
  await p.close();
  return ids[0];
}

const opts = await ctx.newPage();
await opts.goto(`chrome-extension://${id}/options.html`);
await opts.evaluate(async (s) => {
  await chrome.storage.local.set({ site: s, resume: { text: "Backend developer.\nBuilt payment APIs in Java and Python on Postgres.\nLed weekly demos to stakeholders, strong communication.", savedAt: new Date().toISOString() } });
}, site);

const results = {};
for (const [url, file] of Object.entries(PAGES)) {
  const page = await ctx.newPage();
  await page.goto(url);
  const tabId = await opts.evaluate(async (u) => (await chrome.tabs.query({})).find((t) => t.url === u)?.id, url);
  const popup = await ctx.newPage();
  popup.on("pageerror", (e) => console.log("popup error:", e.message));
  await popup.goto(`chrome-extension://${id}/popup.html?tab=${tabId}`);
  await popup.waitForFunction(() => !document.body.innerText.includes("Looking up the company") && !document.body.innerText.includes("Reading this page"), null, { timeout: 10000 });
  results[file] = {
    title: await popup.locator("h1").innerText(),
    company: await popup.locator("input[aria-label=Company]").inputValue(),
    skills: await popup.locator(".chips").first().locator(".chip").allInnerTexts().catch(() => []),
    preferred: await popup.locator(".chip.pref").allInnerTexts(),
    have: await popup.locator(".chip.have").allInnerTexts(),
    quotes: await popup.locator(".chip").evaluateAll((els) => els.map((e) => e.title.split("\n")[0])),
    text: await popup.locator("main").innerText(),
  };
  if (shots) await popup.addStyleTag({ content: "main { max-height: none }" });
  if (shots) await popup.screenshot({ path: path.join(shots, file.replace(".html", ".png")), fullPage: true });
  await popup.close();
  await page.close();
}
await ctx.close();
server.close();

for (const [f, r] of Object.entries(results)) console.log(f, JSON.stringify({ ...r, text: undefined, quotes: undefined }));
console.log("lookup requests:", JSON.stringify(seen));

const li = results["linkedin.html"];
assert.equal(li.title, "Backend Engineer");
assert.equal(li.company, "Acmepay");
for (const s of ["Java", "Go", "Python", "Rust", "SQL", "PostgreSQL", "Kafka"]) assert.ok(li.skills.includes(s), `linkedin: ${s}`);
assert.deepEqual(li.preferred.sort(), ["AWS", "Fintech", "Kubernetes", "Payments"].sort());
assert.doesNotMatch(li.text, /\bfalse\b/);
assert.ok(li.have.includes("Java") && li.have.includes("PostgreSQL"));
assert.match(li.text, /Payment gateway and business banking/);
assert.match(li.text, /This role on startup-intel/i);

const lr = results["linkedin-renamed.html"];
assert.equal(lr.title, "Backend Engineer");
assert.equal(lr.company, "Acmepay");
assert.match(lr.text, /This role on startup-intel/i);

// A real posting (Eltropy, LinkedIn guest page, 1 Dec 2026). Every skill must
// be in the posting, each quoted from its own line, none from the job list.
const lg = results["linkedin-guest.html"];
assert.equal(lg.title, "Senior Backend Engineer");
assert.equal(lg.company, "Eltropy");
for (const s of ["Java", "Go", "PHP", "MongoDB", "Redis", "PostgreSQL", "AWS", "Docker", "Kubernetes", "SQL", "Git", "Communication", "Problem solving"])
  assert.ok(lg.skills.includes(s) || lg.preferred.includes(s), `guest: missing ${s}`);
for (const s of ["Tableau", "Excel", "Figma", "Python"]) assert.ok(![...lg.skills, ...lg.preferred].includes(s), `guest: invented ${s}`);
assert.deepEqual(lg.preferred, ["Node.js"]);
for (const q of lg.quotes) assert.ok(q.length < 300 && !/About The Job/.test(q), `quote is not one line: ${q.slice(0, 80)}`);

const nk = results["naukri.html"];
assert.equal(nk.title, "Data Analyst");
assert.equal(nk.company, "Zestmoney Technologies Pvt Ltd");
assert.ok(nk.skills.includes("Data Visualization") && nk.skills.includes("Excel"));
assert.ok(nk.preferred.includes("Tableau"));
assert.match(nk.text, /isn't in startup-intel yet/);

const gj = results["careers-jsonld.html"];
assert.equal(gj.title, "Product Designer");
assert.equal(gj.company, "Grocerly");
assert.ok(gj.skills.includes("Figma") && gj.skills.includes("User research"));
assert.deepEqual(gj.preferred, ["Webflow"]);

const kk = results["careers-plain.html"];
assert.equal(kk.title, "Senior Frontend Engineer");
assert.ok(/kitekart/i.test(kk.company));
assert.ok(kk.skills.includes("React") && kk.skills.includes("GraphQL"));
assert.deepEqual(kk.preferred, ["Next.js"]);

// Privacy: only company, domain and title ever leave the browser.
for (const q of seen) assert.ok(q.company?.some(Boolean) || q.domain, "lookup sent without a company");
for (const q of seen) for (const k of Object.keys(q)) assert.ok(["company", "domain", "title"].includes(k), `sent ${k}`);
console.log("e2e: all checks passed");
