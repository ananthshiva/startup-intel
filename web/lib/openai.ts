// OpenAI's GPT models, called from the visitor's browser with the visitor's
// own key. See ai-key.ts for where the key is kept and where it is sent.
// Plain fetch to api.openai.com only, like the other two providers.

import { AiKeyError, byVersionDesc, sleep, strictSchema } from "./ai-common";

const API = "https://api.openai.com/v1";

function explain(status: number, body: string): string {
  if (status === 401) return "OpenAI says this key isn't valid.";
  if (status === 403) return "This key isn't allowed to use these OpenAI models. Check its permissions on the OpenAI Platform.";
  if (status === 429 && /insufficient_quota/i.test(body))
    return "Your OpenAI account is out of credit. Add some on the OpenAI Platform, then try again.";
  if (status === 429) return "Your key has hit its OpenAI rate limit. Try again in a minute.";
  if (status >= 500) return "OpenAI is having trouble right now (this isn't your key). Try again in a few minutes.";
  return `OpenAI returned an error (${status}).`;
}

const newest = byVersionDesc((n) => n.split("-")[1] ?? "");
const family = (ids: string[], re: RegExp) => ids.filter((m) => re.test(m)).sort(newest);

// Model names change every few months, so ask the API what this key can use.
// Order: newest everyday model ("sol"), newest low-cost model ("luna"), then
// older naming schemes (gpt-5.4-mini, plain gpt-5.4) for keys without those.
export async function pickModels(key: string): Promise<string[]> {
  const res = await fetch(`${API}/models`, { headers: { Authorization: `Bearer ${key}` } });
  if (!res.ok) throw new AiKeyError(explain(res.status, await res.text()), res.status);
  const ids: string[] = ((await res.json()).data ?? []).map((m: { id: string }) => m.id);
  const order = [
    ...family(ids, /^gpt-\d+(\.\d+)?-sol$/).slice(0, 1),
    ...family(ids, /^gpt-\d+(\.\d+)?-luna$/).slice(0, 1),
    ...family(ids, /^gpt-\d+(\.\d+)?-mini$/).slice(0, 1),
    ...family(ids, /^gpt-\d+(\.\d+)?$/).slice(0, 1),
  ];
  if (!order.length) throw new AiKeyError("This key can't use any current GPT model.");
  return order;
}

/** The answer's text from a Responses API reply. */
function outputText(data: { output?: { type: string; content?: { type: string; text?: string }[] }[] }): string | undefined {
  for (const item of data.output ?? [])
    if (item.type === "message")
      for (const c of item.content ?? []) if (c.type === "output_text" && typeof c.text === "string") return c.text;
}

export async function generateJson(
  key: string,
  models: string[],
  prompt: string,
  schema: object,
): Promise<{ result: unknown; model: string }> {
  let last: AiKeyError | null = null;
  for (const model of models) {
    const body = JSON.stringify({
      model,
      input: prompt,
      text: { format: { type: "json_schema", name: "result", strict: true, schema: strictSchema(schema) } },
      store: false, // don't keep the request on OpenAI's side for later retrieval
    });
    for (let attempt = 0; attempt < 2; attempt++) {
      if (last && ((last.status ?? 0) === 429 || (last.status ?? 0) >= 500)) await sleep(4000 * (attempt + 1));
      const res = await fetch(`${API}/responses`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
        body,
      });
      if (res.ok) {
        const data = await res.json();
        if (data?.status === "incomplete") {
          last = new AiKeyError("GPT's answer was cut off before it finished.");
          break;
        }
        const text = outputText(data);
        if (typeof text === "string") {
          try {
            return { result: JSON.parse(text), model };
          } catch {}
        }
        last = new AiKeyError("GPT's answer wasn't readable (it may have declined).");
        continue;
      }
      const text = await res.text();
      last = new AiKeyError(explain(res.status, text), res.status);
      if (res.status === 404 || (res.status === 400 && /model/i.test(text))) break; // next model
      if (res.status === 429 && /insufficient_quota/i.test(text)) throw last;
      if (res.status !== 429 && res.status < 500) throw last;
    }
  }
  throw last ?? new AiKeyError("OpenAI call failed.");
}
