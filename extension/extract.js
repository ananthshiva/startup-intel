// Injected into the tab the reader has open, only when they click the
// extension. It reads what is already on screen and returns it; it never
// fetches other pages, scrolls, clicks or stores anything. The last
// expression is the value returned to the popup.

(() => {
  const MAX = 30000;
  const txt = (el) => (el ? (el.innerText || el.textContent || "").replace(/ /g, " ").trim() : "");
  const first = (sels) => {
    for (const s of sels) {
      const el = document.querySelector(s);
      if (el && txt(el)) return el;
    }
    return null;
  };
  const meta = (name) =>
    document.querySelector(`meta[property="${name}"], meta[name="${name}"]`)?.getAttribute("content")?.trim() || "";
  // Text with its line breaks kept. innerText loses them when the element is
  // hidden or clamped (LinkedIn's "Show more"), and textContent glues
  // "About the job" onto the next sentence, so build lines from the HTML.
  // DOMParser makes an inert document: nothing in it loads or runs.
  const htmlToText = (html) => {
    const d = new DOMParser().parseFromString(
      String(html || "")
        .replace(/\s+/g, " ")
        .replace(/<\s*br\s*\/?>/gi, "\n")
        .replace(/<\/(p|li|div|h[1-6]|ul|ol|tr|section|header|article)>/gi, "$&\n")
        .replace(/<li[^>]*>/gi, "\n• "),
      "text/html",
    );
    d.querySelectorAll("script, style, button, noscript, svg").forEach((e) => e.remove());
    return (d.body.textContent || "")
      .split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean).join("\n");
  };
  const blockText = (el) => (el ? htmlToText(el.innerHTML) : "");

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
      const loc = [].concat(node.jobLocation || [])[0]?.address;
      jsonld = {
        title: node.title || "",
        company: (typeof org === "string" ? org : org?.name) || "",
        companyUrl: (typeof org === "object" && (org?.sameAs || org?.url)) || "",
        description: htmlToText(node.description).slice(0, MAX),
        skills: [].concat(node.skills || []).join(", "),
        location: loc ? [loc.addressLocality, loc.addressRegion].filter(Boolean).join(", ") : "",
        datePosted: node.datePosted || "",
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

  // 2. Site-specific reading for the two job sites, where the visible page is
  //    richer than the structured data (or there is none, when signed in).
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
        const panel = document.querySelector(".jobs-search__job-details, .job-view-layout, .scaffold-layout__detail, main") || document;
        for (const a of panel.querySelectorAll('a[href*="/company/"]')) {
          const t = txt(a) || a.getAttribute("aria-label") || "";
          if (t && t.length < 80 && !/logo|followers/i.test(t)) return t.replace(/^Company,?\s*/i, "").trim();
        }
        return "";
      })(),
      description: blockText(first([
        "#job-details", ".jobs-description__content", ".jobs-description-content__text",
        ".show-more-less-html__markup", ".description__text",
      ])).slice(0, MAX),
      skills: "",
    };
  } else if (/(^|\.)naukri\.com$/.test(host)) {
    site = {
      name: "naukri",
      title: txt(first(['[class*="jd-header-title"]', "header h1", "main h1", "h1"])),
      company: txt(first(['[class*="jd-header-comp-name"] a', '[class*="jd-header-comp-name"]', ".jd-header-comp-name"])),
      description: blockText(first(['[class*="dang-inner-html"]', '[class*="job-desc"]', "section.job-desc"])).slice(0, MAX),
      skills: [...document.querySelectorAll('[class*="key-skill"] a, [class*="key-skill"] span.chip, .key-skill a')]
        .map(txt).filter((s) => s && s.length < 60).join(", "),
    };
  }

  // 3. Whatever any page has, for company careers pages without structured data.
  const main = first(["main", "article", '[role="main"]', "#content", ".content"]) || document.body;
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
      text: blockText(main).slice(0, MAX),
    },
  };
})();
