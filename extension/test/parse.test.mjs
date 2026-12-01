// Unit checks for the page interpretation. Run: node --test extension/test/
import test from "node:test";
import assert from "node:assert/strict";
import { fromUrl, interpret, extractSkills, extractResponsibilities, experience, matchSkill } from "../lib/parse.js";

test("company from URL", () => {
  assert.deepEqual(fromUrl("https://careers.razorpay.com/jobs/1").names, ["razorpay"]);
  assert.equal(fromUrl("https://careers.razorpay.com/jobs/1").domain, "razorpay.com");
  assert.equal(fromUrl("https://www.acme.co.in/careers").domain, "acme.co.in");
  assert.deepEqual(fromUrl("https://jobs.lever.co/cred/abc").names, ["cred"]);
  assert.deepEqual(fromUrl("https://zepto.keka.com/careers/jobdetails/1").names, ["zepto"]);
  assert.equal(fromUrl("https://www.linkedin.com/jobs/view/1").kind, "jobsite");
});

test("title and company from a plain page", () => {
  const j = interpret({ url: "https://kitekart.com/careers/x", generic: { h1: "Senior Frontend Engineer", docTitle: "Senior Frontend Engineer - Kitekart Careers", text: "Responsibilities\nBuild" } });
  assert.equal(j.title, "Senior Frontend Engineer");
  assert.deepEqual(j.companies, ["Kitekart"]);
  assert.equal(j.domain, "kitekart.com");
});

test("required vs preferred, with the quoted line", () => {
  const s = extractSkills("Requirements\n• Python and SQL\nNice to have\n• Docker\n• Knowledge of Kafka is a plus");
  const by = Object.fromEntries(s.map((x) => [x.name, x]));
  assert.equal(by.Python.importance, "required");
  assert.equal(by.Docker.importance, "preferred");
  assert.equal(by.Kafka.importance, "preferred");
  assert.equal(by.SQL.quote, "• Python and SQL");
});

test("no false skills from ordinary words", () => {
  const s = extractSkills("We go above and beyond. Our R&D team will excel. Node of the network.").map((x) => x.name);
  assert.deepEqual(s, []);
});

test("key skills tags are kept even when unknown", () => {
  const s = extractSkills("", "SQL, Data Visualization");
  assert.deepEqual(s.map((x) => x.name), ["SQL", "Data Visualization"]);
});

test("responsibilities and experience", () => {
  const d = "What you'll do\n• Build payment APIs for merchants.\n• Own services end to end.\nRequirements\n• 3+ years in Java";
  assert.deepEqual(extractResponsibilities(d), ["Build payment APIs for merchants.", "Own services end to end."]);
  assert.match(experience(d), /3\+ years in Java/);
});

test("resume match accepts other spellings", () => {
  assert.equal(matchSkill({ name: "PostgreSQL" }, "Built APIs on Postgres and Redis").found, true);
  assert.equal(matchSkill({ name: "Kafka" }, "Built APIs on Postgres").found, false);
});

test("LinkedIn company from the tab title when the panel has none", () => {
  const j = interpret({ url: "https://www.linkedin.com/jobs/search/?currentJobId=1", site: { name: "linkedin", title: "Backend Engineer", company: "", description: "" },
    generic: { docTitle: "(12) Backend Engineer | Acmepay | LinkedIn" } });
  assert.deepEqual(j.companies, ["Acmepay"]);
});

test("only the optional clause is optional", () => {
  const by = Object.fromEntries(extractSkills("The ideal candidate has a strong background in PHP and Java, with optional experience in Golang and Node.js.").map((x) => [x.name, x.importance]));
  assert.deepEqual(by, { PHP: "required", Java: "required", Go: "preferred", "Node.js": "preferred" });
  const nice = extractSkills("Nice to have: Docker, Kubernetes").map((x) => x.importance);
  assert.deepEqual(nice, ["preferred", "preferred"]);
});
