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

// A stand-in for the site's /api/lookup that knows one company, and its
// /api/linkedin that takes a company page's details.
const seen = [];
const saved = [];
const server = http.createServer((req, res) => {
  const u = new URL(req.url, "http://x");
  const cors = { "access-control-allow-origin": "*", "access-control-allow-methods": "POST", "access-control-allow-headers": "content-type" };
  if (u.pathname === "/api/linkedin") {
    if (req.method === "OPTIONS") return res.writeHead(204, cors).end();
    let body = "";
    req.on("data", (d) => (body += d));
    req.on("end", () => {
      saved.push(JSON.parse(body));
      res.writeHead(202, { "content-type": "application/json", ...cors });
      res.end(JSON.stringify({ queued: true }));
    });
    return;
  }
  seen.push(Object.fromEntries([...u.searchParams.keys()].map((k) => [k, u.searchParams.getAll(k)])));
  const names = u.searchParams.getAll("company").map((s) => s.toLowerCase());
  const body = names.includes("acmepay") || u.searchParams.get("domain") === "acmepay.com"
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
  "https://in.linkedin.com/company/acmepay?trk=public_jobs": "linkedin-company-guest.html",
  "https://www.linkedin.com/company/grocerly/about/": "linkedin-company-about.html",
  "https://www.linkedin.com/company/kitekart/": "linkedin-company-home.html",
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
  await chrome.storage.local.set({ site: s });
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
  const save = popup.locator("button", { hasText: /^Save to / });
  if (await save.count()) {
    await save.click();
    await popup.waitForFunction(() => /Saved\.|Couldn't save/.test(document.body.innerText), null, { timeout: 10000 });
  }
  results[file] = {
    title: await popup.locator("h1").innerText(),
    company: await popup.locator("input[aria-label=Company]").inputValue({ timeout: 500 }).catch(() => null),
    add: await popup.locator("a.btn", { hasText: /^Add / }).getAttribute("href").catch(() => null),
    text: await popup.locator("main").innerText(),
  };
  if (shots) await popup.addStyleTag({ content: "main { max-height: none }" });
  if (shots) await popup.screenshot({ path: path.join(shots, file.replace(".html", ".png")), fullPage: true });
  await popup.close();
  await page.close();
}
await ctx.close();
server.close();

for (const [f, r] of Object.entries(results)) console.log(f, JSON.stringify({ ...r, text: undefined }));
console.log("lookup requests:", JSON.stringify(seen));

const params = (href) => Object.fromEntries(new URL(href).searchParams);

const li = results["linkedin.html"];
assert.equal(li.title, "Backend Engineer");
assert.equal(li.company, "Acmepay");
assert.match(li.text, /Payment gateway and business banking/);
assert.match(li.text, /This role on startup-intel/i);
assert.equal(li.add, null, "covered company: no add button");
assert.doesNotMatch(li.text, /\bfalse\b|Skills asked for/i);

const lr = results["linkedin-renamed.html"];
assert.equal(lr.company, "Acmepay");

const lg = results["linkedin-guest.html"];
assert.equal(lg.title, "Senior Backend Engineer");
assert.equal(lg.company, "Eltropy");
assert.match(lg.text, /Eltropy isn't on startup-intel yet/);
assert.ok(lg.add.startsWith(`${site}/add?`));
assert.deepEqual(params(lg.add), { company: "Eltropy", title: "Senior Backend Engineer" }, "no LinkedIn URL passed on");

const nk = results["naukri.html"];
assert.equal(nk.title, "Data Analyst");
assert.equal(nk.company, "Zestmoney Technologies Pvt Ltd");
assert.deepEqual(params(nk.add), { company: "Zestmoney Technologies Pvt Ltd", title: "Data Analyst" });

const gj = results["careers-jsonld.html"];
assert.equal(gj.company, "Grocerly");
assert.deepEqual(params(gj.add), { company: "Grocerly", title: "Product Designer", domain: "grocerly.in",
  url: "https://careers.grocerly.in/jobs/product-designer" });

const kk = results["careers-plain.html"];
assert.equal(kk.company, "Kitekart");
assert.equal(params(kk.add).domain, "kitekart.com");

const cg = results["linkedin-company-guest.html"];
assert.equal(cg.title, "Acmepay");
assert.match(cg.text, /Founded\s+2014/);
assert.match(cg.text, /Team size\s+1,001-5,000 employees/);
assert.match(cg.text, /Saved\. startup-intel checks the details/);
assert.equal(saved.length, 1, "one save, from the company page whose company is covered");
assert.deepEqual(saved[0], {
  company_slug: "acmepay",
  linkedin_url: "https://www.linkedin.com/company/acmepay/",
  name: "Acmepay",
  facts: {
    website: { value: "https://acmepay.com", quote: "Website: https://acmepay.com" },
    industry: { value: "Financial Services", quote: "Industry: Financial Services" },
    team_size: { value: "1,001-5,000 employees", quote: "Company size: 1,001-5,000 employees" },
    headquarters: { value: "Bengaluru, Karnataka", quote: "Headquarters: Bengaluru, Karnataka" },
    founded: { value: "2014", quote: "Founded: 2014" },
    specialties: { value: "Payments, Payment Gateway, Business Banking, and Payroll", quote: "Specialties: Payments, Payment Gateway, Business Banking, and Payroll" },
  },
});

const ca = results["linkedin-company-about.html"];
assert.equal(ca.title, "Grocerly");
assert.match(ca.text, /Team size\s+201-500 employees/);
assert.doesNotMatch(ca.text, /associated members/);
assert.match(ca.text, /Grocerly isn't on startup-intel yet/);
assert.deepEqual(params(ca.add), { company: "Grocerly", domain: "grocerly.in" }, "no LinkedIn URL passed on");

const ch = results["linkedin-company-home.html"];
assert.match(ch.text, /Open the About tab/);

// Privacy: only company, domain and title ever leave the browser.
for (const q of seen) assert.ok(q.company?.some(Boolean) || q.domain, "lookup sent without a company");
for (const q of seen) for (const k of Object.keys(q)) assert.ok(["company", "domain", "title"].includes(k), `sent ${k}`);
console.log("e2e: all checks passed");
