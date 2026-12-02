// A small fixed-window rate limiter, kept in the server's memory. No paid
// service and no database call per request.
//
// It is per instance: on Vercel each warm function instance keeps its own
// counts, so a client spread across instances gets a little more than the
// limit. That is fine for its job, which is to stop one client from hammering
// the site (and through it, Supabase and GitHub Actions) in a loop. Requests
// the platform's own firewall blocks never reach this code at all.

type Window = { start: number; count: number };

const buckets = new Map<string, Map<string, Window>>();
const MAX_KEYS = 10_000; // bound the memory a flood of distinct addresses can take

export type Limit = { ok: boolean; retryAfter: number };

export function hit(bucket: string, key: string, limit: number, windowMs: number, now = Date.now()): Limit {
  let b = buckets.get(bucket);
  if (!b) buckets.set(bucket, (b = new Map()));
  let w = b.get(key);
  if (!w || now - w.start >= windowMs) {
    if (!w && b.size >= MAX_KEYS) {
      for (const [k, v] of b) if (now - v.start >= windowMs) b.delete(k);
      if (b.size >= MAX_KEYS) b.delete(b.keys().next().value!); // drop the oldest
    }
    w = { start: now, count: 0 };
    b.set(key, w);
  }
  w.count++;
  return { ok: w.count <= limit, retryAfter: Math.max(1, Math.ceil((w.start + windowMs - now) / 1000)) };
}

// The caller's address. Vercel sets x-real-ip and the first x-forwarded-for
// entry itself, so a client can't pick its own.
export function clientIp(headers: Headers): string {
  return headers.get("x-real-ip")?.trim() || headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "unknown";
}

export function _reset() {
  buckets.clear();
}
