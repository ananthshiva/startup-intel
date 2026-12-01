// Injected into the tab the reader has open, only when they click the
// extension. It reads the role title and company name already on screen and
// returns them; it never fetches other pages, scrolls, clicks or stores
// anything. The last expression is the value returned to the popup.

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

  // 3. What any page has, for careers pages without structured data.
  return {
    url: location.href,
    host,
    jsonld,
    site,
    generic: {
      h1: txt(document.querySelector("h1")).slice(0, 200),
      ogSite: meta("og:site_name"),
      ogTitle: meta("og:title"),
      docTitle: document.title,
    },
  };
})();
