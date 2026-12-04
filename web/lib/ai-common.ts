// Helpers shared by the three providers' clients (anthropic.ts, openai.ts, gemini.ts).

export class AiKeyError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

export const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * Anthropic's and OpenAI's strict JSON modes need every object to list all its
 * properties as required and forbid extra ones. Our schemas already require
 * every field, so this changes nothing about what a valid answer is.
 */
export function strictSchema(s: unknown): unknown {
  if (Array.isArray(s)) return s.map(strictSchema);
  if (!s || typeof s !== "object") return s;
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(s)) out[k] = k === "enum" ? v : strictSchema(v);
  if (out.type === "object" && out.properties && typeof out.properties === "object") {
    out.required = Object.keys(out.properties);
    out.additionalProperties = false;
  }
  return out;
}

/** Sort "gemini-3.6-flash"-style or "gpt-6.2-sol"-style names newest version first. */
export function byVersionDesc(pick: (name: string) => string) {
  const version = (n: string) => pick(n).split(".").map(Number);
  return (a: string, b: string) => {
    const [x, y] = [version(a), version(b)];
    for (let i = 0; i < Math.max(x.length, y.length); i++)
      if ((x[i] ?? 0) !== (y[i] ?? 0)) return (y[i] ?? 0) - (x[i] ?? 0);
    return 0;
  };
}
