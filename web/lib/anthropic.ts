// Anthropic's Claude, called from the visitor's browser with the visitor's own
// key. See ai-key.ts for where the key is kept and where it is sent.
//
// Plain fetch, like the Gemini and OpenAI clients: the only host this file
// talks to is api.anthropic.com, which is easy to check by reading it.
// Anthropic requires the "direct browser access" header for calls made from a
// web page; it is what lets a visitor's key be used without a server of ours.

import { AiKeyError, sleep, strictSchema } from "./ai-common";

const API = "https://api.anthropic.com/v1";

// Best first. Extraction from a few pages is a light task, so we run at low
// effort; Opus 5.5 at low effort is accurate at copying exact quotes, which is
// what decides how many items pass our checks.
const PREFERRED = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"];
// Models that accept server-side refusal fallbacks (Haiku 5.5 has none).
const FALLBACKS = new Set(["claude-opus-5-5", "claude-sonnet-5-5"]);

function headers(key: string, extra: Record<string, string> = {}): Record<string, string> {
  return {
    "x-api-key": key,
    "anthropic-version": "2023-06-01",
    "anthropic-dangerous-direct-browser-access": "true",
    ...extra,
  };
}

function explain(status: number, body: string): string {
  if (status === 401) return "Anthropic says this key isn't valid.";
  if (status === 403) return "This key isn't allowed to use the Claude API. Check it in the Claude Console.";
  if (status === 400 && /credit balance/i.test(body))
    return "Your Anthropic account is out of credit. Add some in the Claude Console, then try again.";
  if (status === 429) return "Your key has hit its Anthropic rate limit. Try again in a minute.";
  if (status === 529 || status === 500 || status === 503)
    return "Claude is overloaded right now (this isn't your key). Try again in a few minutes.";
  return `Claude returned an error (${status}).`;
}

export async function pickModels(key: string): Promise<string[]> {
  const res = await fetch(`${API}/models?limit=100`, { headers: headers(key) });
  if (!res.ok) throw new AiKeyError(explain(res.status, await res.text()), res.status);
  const ids: string[] = ((await res.json()).data ?? []).map((m: { id: string }) => m.id);
  const order = PREFERRED.filter((m) => ids.includes(m));
  // A key whose organisation can't see our preferred models: use the newest
  // Opus or Sonnet it can (the list is newest first).
  if (!order.length) order.push(...ids.filter((m) => /^claude-(opus|sonnet)-/.test(m)).slice(0, 1));
  if (!order.length) throw new AiKeyError("This key can't use any current Claude Opus or Sonnet model.");
  return order;
}

export async function generateJson(
  key: string,
  models: string[],
  prompt: string,
  schema: object,
): Promise<{ result: unknown; model: string }> {
  let last: AiKeyError | null = null;
  for (const model of models) {
    const current = PREFERRED.includes(model);
    const body = JSON.stringify({
      model,
      max_tokens: 16000,
      messages: [{ role: "user", content: prompt }],
      output_config: {
        ...(current ? { effort: "low" } : {}),
        format: { type: "json_schema", schema: strictSchema(schema) },
      },
      // If a safety classifier declines, Anthropic re-runs it on its recommended model.
      ...(FALLBACKS.has(model) ? { fallbacks: "default" } : {}),
    });
    const extra: Record<string, string> = { "Content-Type": "application/json" };
    if (FALLBACKS.has(model)) extra["anthropic-beta"] = "server-side-fallback-2026-07-01";
    for (let attempt = 0; attempt < 2; attempt++) {
      if (last && [429, 500, 503, 529].includes(last.status ?? 0)) await sleep(4000 * (attempt + 1));
      const res = await fetch(`${API}/messages`, { method: "POST", headers: headers(key, extra), body });
      if (res.ok) {
        const data = await res.json();
        if (data?.stop_reason === "refusal") {
          last = new AiKeyError("Claude declined this request.");
          break; // try the next model
        }
        if (data?.stop_reason === "max_tokens") {
          last = new AiKeyError("Claude's answer was cut off before it finished.");
          break;
        }
        const text = (data?.content ?? []).find((b: { type: string }) => b.type === "text")?.text;
        if (typeof text === "string") {
          try {
            // The fallback model, if one answered, is the one to credit.
            return { result: JSON.parse(text), model: typeof data.model === "string" ? data.model : model };
          } catch {}
        }
        last = new AiKeyError("Claude's answer wasn't readable.");
        continue;
      }
      const text = await res.text();
      last = new AiKeyError(explain(res.status, text), res.status);
      if (res.status === 404) break; // this model isn't available to the key: next one
      if (![429, 500, 503, 529].includes(res.status)) throw last; // a bad key won't work on another model either
    }
  }
  throw last ?? new AiKeyError("Claude call failed.");
}
