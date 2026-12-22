// Injected into the tab the reader has open, only when they click the
// extension. On a job page it reads the role title and company name already on
// screen; on a LinkedIn company page, the company's About details. It never
// fetches other pages, scrolls, clicks or stores anything. The last expression
// is the value returned to the popup.

(() => {
  const txt = (el) => (el ? (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim() : "");
  const first = (sels) => {
    for (const s of sels) {
      const el = document.querySelector(s);
      if (el && txt(el)) return el;
    }
    return null;
  };
  const meta = (name) =>
    document.querySelector(`meta[property="${name}"], meta[name="${name}"]`)?.getAttribute("content")?.trim() || "";

  // 1. Structured data: most careers pages, Naukri and LinkedIn's public pages
  //    publish a schema.org JobPosting for search engines.
  let jsonld = null;
  const visit = (node) => {
    if (!node || jsonld) return;
    if (Array.isArray(node)) return node.forEach(visit);
    if (typeof node !== "object") return;
    const t = node["@type"];
    if (t === "JobPosting" || (Array.isArray(t) && t.includes("JobPosting"))) {
      const org = node.hiringOrganization;
      jsonld = {
        title: node.title || "",
        company: (typeof org === "string" ? org : org?.name) || "",
        companyUrl: (typeof org === "object" && (org?.sameAs || org?.url)) || "",
      };
      return;
    }
    if (node["@graph"]) visit(node["@graph"]);
  };
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      visit(JSON.parse(s.textContent));
    } catch {}
  }

  // 2. The job panel on the two job sites.
  const host = location.hostname.replace(/^www\./, "");
  let site = null;
  if (/(^|\.)linkedin\.com$/.test(host)) {
    site = {
      name: "linkedin",
      title: txt(first([
        ".job-details-jobs-unified-top-card__job-title h1", ".job-details-jobs-unified-top-card__job-title",
        ".jobs-unified-top-card__job-title", ".top-card-layout__title", "h1.t-24", "main h1",
      ])),
      company: txt(first([
        ".job-details-jobs-unified-top-card__company-name a", ".job-details-jobs-unified-top-card__company-name",
        ".jobs-unified-top-card__company-name a", ".topcard__org-name-link", ".top-card-layout__second-subline a",
      ])) || (() => {
        // LinkedIn renames its classes often; the company is still the first
        // named link to a /company/ page in the job panel.
        const panel = document.querySelector(".jobs-search__job-details, .job-view-layout, .scaffold-layout__detail, .details-pane, main") || document;
        for (const a of panel.querySelectorAll('a[href*="/company/"]')) {
          const t = txt(a) || a.getAttribute("aria-label") || "";
          if (t && t.length < 80 && !/logo|followers/i.test(t)) return t.replace(/^Company,?\s*/i, "").trim();
        }
        return "";
      })(),
    };
  } else if (/(^|\.)naukri\.com$/.test(host)) {
    site = {
      name: "naukri",
      title: txt(first(['[class*="jd-header-title"]', "header h1", "main h1", "h1"])),
      company: txt(first(['[class*="jd-header-comp-name"] a', '[class*="jd-header-comp-name"]', ".jd-header-comp-name"])),
    };
  }

  // 3. A LinkedIn company page (linkedin.com/company/<name>/, or its About
  //    tab): the About details, as label and value pairs. Signed out, LinkedIn
  //    shows them on the main page; signed in, on the About tab. Both put them
  //    in a <dl> of <dt> labels, each followed by one or more <dd> values.
  let companyPage = null;
  if (site?.name === "linkedin" && /^\/company\/[^/]+/.test(location.pathname)) {
    const about = [];
    for (const dl of document.querySelectorAll("dl")) {
      for (const dt of dl.querySelectorAll("dt")) {
        const values = [];
        for (let el = dt.nextElementSibling; el && el.tagName === "DD"; el = el.nextElementSibling) values.push(txt(el).slice(0, 600));
        // Signed-out pages wrap each pair in a <div>, so the <dd> follows the <dt> inside it.
        if (!values.length && dt.parentElement?.tagName === "DIV")
          for (const dd of dt.parentElement.querySelectorAll("dd")) values.push(txt(dd).slice(0, 600));
        if (txt(dt) && values.length && about.length < 30) about.push([txt(dt).slice(0, 60), values.slice(0, 3)]);
      }
    }
    let org = null;
    for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
      try {
        const nodes = [JSON.parse(s.textContent)].flat().flatMap((n) => n?.["@graph"] ?? [n]);
        const o = nodes.find((n) => n?.["@type"] === "Organization");
        if (o) org = { name: String(o.name || ""), sameAs: String(o.sameAs || "") };
      } catch {}
    }
    companyPage = {
      name: txt(first([".top-card-layout__title", ".org-top-card-summary__title", "main h1", "h1"])).slice(0, 120),
      about,
      org,
    };
  }

  // 4. What any page has, for careers pages without structured data.
  return {
    url: location.href,
    host,
    jsonld,
    site,
    companyPage,
    generic: {
      h1: txt(document.querySelector("h1")).slice(0, 200),
      ogSite: meta("og:site_name"),
      ogTitle: meta("og:title"),
      docTitle: document.title,
    },
  };
})();
