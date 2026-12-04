// Server only. Fetch a company's own pages and reduce them to text, like
// fetchers/intel/pages.py, so a visitor's browser can send them to the visitor's model.
// Only websites from our own company list are fetched, never a URL a visitor
// supplies. When a result comes back, the checker fetches the pages again
// itself rather than trusting this text.

const UA = "Mozilla/5.0 (compatible; startup-intel/0.1; +https://github.com/ananthshiva/startup-intel)";
const PATHS = ["", "/about", "/about-us", "/company", "/customers"];
const META = /<meta[^>]+(?:name|property)=["'](?:description|og:description)["'][^>]*content=["']([^"']+)/gi;

const ENTITIES: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };
const unescape = (s: string) =>
  s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e: string) =>
    e[0] === "#"
      ? String.fromCodePoint(e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10))
      : (ENTITIES[e.toLowerCase()] ?? m),
  );

export function pageText(raw: string): string {
  raw = raw.replace(/<(script|style|noscript|svg|template)[^>]*>[\s\S]*?<\/\1>/gi, " ").replace(/<!--[\s\S]*?-->/g, " ");
  const metas = [...raw.matchAll(META)].map((m) => m[1]);
  let text = raw.replace(/<br\s*\/?>|<\/(p|div|li|h\d|section|header|footer|tr)>/gi, "\n").replace(/<[^>]+>/g, " ");
  text = unescape([...metas, text].join("\n")).replace(/[ \t ]+/g, " ");
  const seen = new Set<string>();
  const out: string[] = [];
  for (const l of text.split("\n").map((l) => l.trim()))
    if (l.length > 2 && !seen.has(l)) {
      seen.add(l);
      out.push(l);
    }
  return out.join("\n");
}

export async function fetchCompanyPages(website: string, maxChars = 30000): Promise<{ url: string; text: string }[]> {
  const base = "https://" + website.trim().replace(/^\/+|\/+$/g, "");
  const results = await Promise.all(
    PATHS.map(async (p) => {
      try {
        const res = await fetch(base + p, {
          headers: { "User-Agent": UA },
          redirect: "follow",
          signal: AbortSignal.timeout(15000),
          next: { revalidate: 86400 },
        });
        if (!res.ok || !(res.headers.get("content-type") ?? "").includes("html")) return null;
        const text = pageText((await res.text()).slice(0, 3_000_000));
        return text.length > 200 ? { url: res.url || base + p, text: text.slice(0, maxChars) } : null;
      } catch {
        return null;
      }
    }),
  );
  const pages: { url: string; text: string }[] = [];
  for (const r of results) if (r && !pages.some((p) => p.url === r.url)) pages.push(r);
  return pages;
}
