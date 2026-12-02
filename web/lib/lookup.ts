// Matching for the browser extension's lookup: which company in our list is
// the one on the job page the reader has open, and which of its roles is it.
// Pure functions, so they can be checked without a database.

const SUFFIXES = /\b(private|pvt|limited|ltd|llp|inc|corp(oration)?|co|company|technologies|technology|tech|labs|solutions|software|india|services|systems|group|global|hq)\b/g;

export function normName(s: string): string {
  return s
    .replace(/\([^)]*\)|\[[^\]]*\]/g, " ") // "Weekday AI (YC W21)"
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/\.(com|in|io|ai|co)\b/g, "")
    .replace(/[^a-z0-9 ]+/g, " ")
    .replace(SUFFIXES, " ")
    .replace(/\s+/g, "")
    .trim();
}

// "https://www.razorpay.com/careers" -> "razorpay.com"; keeps two labels, or three for .co.in style.
export function baseDomain(hostOrUrl: string): string {
  let host = hostOrUrl.toLowerCase().trim();
  try {
    if (host.includes("/")) host = new URL(host.includes("://") ? host : `https://${host}`).hostname;
  } catch {
    return "";
  }
  const parts = host.replace(/^www\./, "").split(".").filter(Boolean);
  const n = /^(co|com|net|org|gov|ac)$/.test(parts[parts.length - 2] ?? "") && parts.length > 2 ? 3 : 2;
  return parts.slice(-n).join(".");
}

type C = { slug: string; name: string; website: string | null };

export function findCompany<T extends C>(companies: T[], names: string[], domain?: string | null): T | null {
  const d = domain ? baseDomain(domain) : "";
  if (d) {
    const hit = companies.find((c) => c.website && baseDomain(c.website) === d);
    if (hit) return hit;
  }
  for (const raw of names) {
    const n = normName(raw);
    if (n.length < 2) continue;
    const hit = companies.find((c) => normName(c.name) === n || c.slug.replace(/-/g, "") === n);
    if (hit) return hit;
  }
  return null;
}

const TITLE_STOP = new Set(["and", "or", "of", "the", "for", "in", "at", "a", "an", "to", "with", "i", "ii", "iii", "-", "remote", "hybrid", "onsite"]);
const ALIAS: Record<string, string> = { sr: "senior", jr: "junior", mgr: "manager", eng: "engineer", dev: "developer", swe: "software engineer", sde: "software engineer" };

export function titleWords(t: string): Set<string> {
  const words = (t.toLowerCase().match(/[a-z0-9+#]+/g) ?? []).flatMap((w) => (ALIAS[w] ?? w).split(" "));
  return new Set(words.filter((w) => !TITLE_STOP.has(w)));
}

// Share of words in common (Jaccard). 1 is the same title, 0 nothing shared.
export function titleScore(a: string, b: string): number {
  const x = titleWords(a);
  const y = titleWords(b);
  if (!x.size || !y.size) return 0;
  let both = 0;
  for (const w of x) if (y.has(w)) both++;
  return both / (x.size + y.size - both);
}
