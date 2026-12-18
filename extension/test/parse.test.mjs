// Unit checks for the page interpretation. Run: node --test extension/test/
import test from "node:test";
import assert from "node:assert/strict";
import { fromUrl, interpret, interpretCompanyPage, linkedinCompanyUrl } from "../lib/parse.js";

test("company from URL", () => {
  assert.deepEqual(fromUrl("https://careers.razorpay.com/jobs/1").names, ["razorpay"]);
  assert.equal(fromUrl("https://careers.razorpay.com/jobs/1").domain, "razorpay.com");
  assert.equal(fromUrl("https://www.acme.co.in/careers").domain, "acme.co.in");
  assert.deepEqual(fromUrl("https://jobs.lever.co/cred/abc").names, ["cred"]);
  assert.deepEqual(fromUrl("https://zepto.keka.com/careers/jobdetails/1").names, ["zepto"]);
  assert.equal(fromUrl("https://www.linkedin.com/jobs/view/1").kind, "jobsite");
});

test("title and company from a plain page", () => {
  const j = interpret({ url: "https://kitekart.com/careers/x", generic: { h1: "Senior Frontend Engineer", docTitle: "Senior Frontend Engineer - Kitekart Careers" } });
  assert.equal(j.title, "Senior Frontend Engineer");
  assert.deepEqual(j.companies, ["Kitekart"]);
  assert.equal(j.domain, "kitekart.com");
});

test("LinkedIn company from the tab title when the panel has none", () => {
  const j = interpret({ url: "https://www.linkedin.com/jobs/search/?currentJobId=1", site: { name: "linkedin", title: "Backend Engineer", company: "", description: "" },
    generic: { docTitle: "(12) Backend Engineer | Acmepay | LinkedIn" } });
  assert.deepEqual(j.companies, ["Acmepay"]);
});

test("a LinkedIn link is never passed on; a careers page link is", () => {
  const li = interpret({ url: "https://www.linkedin.com/jobs/view/1", site: { name: "linkedin", title: "X", company: "Acme" }, generic: {} });
  assert.equal(li.postingUrl, null);
  const cp = interpret({ url: "https://careers.acme.com/jobs/1", generic: { h1: "X" } });
  assert.equal(cp.postingUrl, "https://careers.acme.com/jobs/1");
});

test("LinkedIn company page URL is reduced to the company's page", () => {
  assert.equal(linkedinCompanyUrl("https://in.linkedin.com/company/Acmepay/about/?trk=x"), "https://www.linkedin.com/company/acmepay/");
  assert.equal(linkedinCompanyUrl("https://www.linkedin.com/jobs/view/1"), null);
  assert.equal(linkedinCompanyUrl("https://linkedin.com.evil.io/company/acme"), null);
});

test("About details from a LinkedIn company page", () => {
  const p = interpretCompanyPage({
    url: "https://www.linkedin.com/company/grocerly/about/",
    companyPage: {
      name: "Grocerly",
      about: [
        ["Website", ["http://www.grocerly.in"]],
        ["Industries", ["Retail Groceries"]],
        ["Company size", ["201-500 employees", "342 associated members"]],
        ["Headquarters", ["Mumbai, Maharashtra"]],
        ["Type", ["Privately Held"]],
        ["Founded", ["2021"]],
      ],
    },
  });
  assert.equal(p.linkedinUrl, "https://www.linkedin.com/company/grocerly/");
  assert.equal(p.domain, "grocerly.in");
  assert.deepEqual(Object.keys(p.facts).sort(), ["founded", "headquarters", "industry", "team_size", "website"]);
  assert.deepEqual(p.facts.team_size, { value: "201-500 employees", quote: "Company size: 201-500 employees" });
  assert.deepEqual(p.facts.founded, { value: "2021", quote: "Founded: 2021" });
});

test("odd About values are left out", () => {
  const p = interpretCompanyPage({
    url: "https://www.linkedin.com/company/x/",
    companyPage: { name: "X", about: [["Founded", ["Recently"]], ["Website", ["https://www.linkedin.com/company/x"]], ["Company size", ["Self-employed"]]] },
  });
  assert.deepEqual(p.facts, {});
  assert.equal(p.domain, null);
  assert.equal(interpretCompanyPage({ url: "https://www.linkedin.com/jobs/view/1", companyPage: null }), null);
});
