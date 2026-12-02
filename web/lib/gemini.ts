// The visitor's own Gemini key, used from this browser only.
//
// The key is kept in localStorage on this device. It is sent to Google's
// Gemini API (generativelanguage.googleapis.com) and nowhere else: never to
// startup-intel's server, never logged. Only the model's answer is sent to
// us, and we check it against sources we fetch ourselves before publishing.

const KEY_STORAGE = "si_gemini_key_v1";
const MODELS_STORAGE = "si_gemini_models_v1";
const API = "https://generativelanguage.googleapis.com/v1beta";

export function loadKey(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(KEY_STORAGE);
  } catch {
    return null;
  }
}

export function saveKey(key: string) {
  window.localStorage.setItem(KEY_STORAGE, key.trim());
  window.sessionStorage.removeItem(MODELS_STORAGE);
  window.dispatchEvent(new Event("si-key-changed"));
}

export function clearKey() {
  window.localStorage.removeItem(KEY_STORAGE);
  window.sessionStorage.removeItem(MODELS_STORAGE);
  window.dispatchEvent(new Event("si-key-changed"));
}

export class GeminiError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

function explain(status: number, body: string): string {
  if (status === 400 && /API key not valid|API_KEY_INVALID/i.test(body)) return "Google says this key isn't valid.";
  if (status === 403) return "This key isn't allowed to use the Gemini API. Check it in Google AI Studio.";
  if (status === 429) return "Your key's free Gemini quota is used up for now. It resets daily; try again later.";
  if (status === 503 || status === 500)
    return "Google's Gemini models are overloaded right now (this happens at busy times and isn't your key). Try again in a few minutes.";
  return `Gemini returned an error (${status}).`;
}

const version = (n: string) => (n.split("-")[1] ?? "").split(".").map(Number);
const newer = (a: string, b: string) => {
  const [x, y] = [version(a), version(b)];
  for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (y[i] ?? 0) - (x[i] ?? 0);
  return 0;
};

// Same order as our own runs (fetchers/intel/gemini.py): newest stable flash,
// then flash-lite, then older flash models. Names change often, so ask the API.
export async function pickModels(key: string): Promise<string[]> {
  try {
    const cached = window.sessionStorage.getItem(MODELS_STORAGE);
    if (cached) return JSON.parse(cached);
  } catch {}
  const res = await fetch(`${API}/models?pageSize=200`, { headers: { "x-goog-api-key": key } });
  if (!res.ok) throw new GeminiError(explain(res.status, await res.text()), res.status);
  const models: { name: string; supportedGenerationMethods?: string[] }[] = (await res.json()).models ?? [];
  const names = models
    .filter((m) => m.supportedGenerationMethods?.includes("generateContent"))
    .map((m) => m.name.replace(/^models\//, ""));
  const flash = names.filter((n) => /^gemini-[\d.]+-flash$/.test(n)).sort(newer);
  const lite = names.filter((n) => /^gemini-[\d.]+-flash-lite$/.test(n)).sort(newer);
  const order = [...flash.slice(0, 1), ...lite.slice(0, 1), ...flash.slice(1, 3)];
  if (!order.length) throw new GeminiError("This key can't use any Gemini flash model.");
  try {
    window.sessionStorage.setItem(MODELS_STORAGE, JSON.stringify(order));
  } catch {}
  return order;
}

/** Ask Gemini for JSON matching `schema`. Returns the answer and the model that gave it. */
export async function generateJson(key: string, prompt: string, schema: object): Promise<{ result: unknown; model: string }> {
  const body = JSON.stringify({
    contents: [{ role: "user", parts: [{ text: prompt }] }],
    generationConfig: { temperature: 0, responseMimeType: "application/json", responseSchema: schema },
  });
  let last: GeminiError | null = null;
  const models = await pickModels(key);
  // Like our own runs: two tries per model, backing off when Gemini is busy,
  // then the next model. A 503 ("high demand") is usually over within seconds.
  for (const model of models) {
    for (let attempt = 0; attempt < 2; attempt++) {
      if (last && [429, 500, 503].includes(last.status ?? 0)) await new Promise((r) => setTimeout(r, 4000 * (attempt + 1)));
      const res = await fetch(`${API}/models/${model}:generateContent`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-goog-api-key": key },
        body,
      });
      if (res.ok) {
        const data = await res.json();
        const text = data?.candidates?.[0]?.content?.parts?.[0]?.text;
        if (typeof text === "string") {
          try {
            return { result: JSON.parse(text), model };
          } catch {}
        }
        last = new GeminiError("Gemini's answer wasn't readable.");
        continue;
      }
      last = new GeminiError(explain(res.status, await res.text()), res.status);
      if (![429, 500, 503].includes(res.status)) throw last; // a bad key won't work on another model either
      if (res.status === 429) break; // quota is per model: go straight to the next one
    }
  }
  throw last ?? new GeminiError("Gemini call failed.");
}
