// Unit checks for the page interpretation. Run: node --test extension/test/
import test from "node:test";
import assert from "node:assert/strict";
import { fromUrl, interpret } from "../lib/parse.js";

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
