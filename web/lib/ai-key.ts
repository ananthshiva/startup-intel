// The visitor's own AI key (Anthropic, OpenAI or Gemini), used from this
// browser only.
//
// The key is kept in localStorage on this device. It is sent to its own
// provider's API (api.anthropic.com, api.openai.com or
// generativelanguage.googleapis.com) and nowhere else: never to
// startup-intel's server, never logged. Only the model's answer is sent to us,
// and we check it against sources we fetch ourselves before publishing.

import * as anthropic from "./anthropic";
import * as gemini from "./gemini";
import * as openai from "./openai";

export { AiKeyError } from "./ai-common";

export type Provider = "anthropic" | "openai" | "gemini";
export type SavedKey = { provider: Provider; key: string };

export const PROVIDERS: Record<
  Provider,
  { name: string; company: string; placeholder: string; getKey: string; getKeyLabel: string; free: boolean }
> = {
  anthropic: {
    name: "Claude",
    company: "Anthropic",
    placeholder: "sk-ant-…",
    getKey: "https://console.anthropic.com/settings/keys",
    getKeyLabel: "Claude Console",
    free: false,
  },
  openai: {
    name: "GPT",
    company: "OpenAI",
    placeholder: "sk-…",
    getKey: "https://platform.openai.com/api-keys",
    getKeyLabel: "OpenAI Platform",
    free: false,
  },
  gemini: {
    name: "Gemini",
    company: "Google",
    placeholder: "AIza…",
    getKey: "https://aistudio.google.com/apikey",
    getKeyLabel: "Google AI Studio",
    free: true,
  },
};

const KEY_STORAGE = "si_ai_key_v2";
const OLD_GEMINI_STORAGE = "si_gemini_key_v1"; // keys saved before other providers were supported
export const MODELS_STORAGE = "si_ai_models_v2";

/** Guess the provider from the key's prefix. Null if it doesn't look like any of them. */
export function detectProvider(key: string): Provider | null {
  const k = key.trim();
  if (k.startsWith("sk-ant-")) return "anthropic";
  if (k.startsWith("AIza")) return "gemini";
  if (k.startsWith("sk-")) return "openai";
  return null;
}

export function loadKey(): SavedKey | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY_STORAGE);
    if (raw) {
      const v = JSON.parse(raw);
      if (v && typeof v.key === "string" && v.key && v.provider in PROVIDERS) return v;
    }
    const old = window.localStorage.getItem(OLD_GEMINI_STORAGE);
    if (old) return { provider: "gemini", key: old };
  } catch {}
  return null;
}

function forgetModels() {
  try {
    window.sessionStorage.removeItem(MODELS_STORAGE);
  } catch {}
}

export function saveKey(saved: SavedKey) {
  window.localStorage.setItem(KEY_STORAGE, JSON.stringify({ provider: saved.provider, key: saved.key.trim() }));
  window.localStorage.removeItem(OLD_GEMINI_STORAGE);
  forgetModels();
  window.dispatchEvent(new Event("si-key-changed"));
}

export function clearKey() {
  window.localStorage.removeItem(KEY_STORAGE);
  window.localStorage.removeItem(OLD_GEMINI_STORAGE);
  forgetModels();
  window.dispatchEvent(new Event("si-key-changed"));
}

const api = { anthropic, openai, gemini };

/** The models this key will try, best first. Also checks the key with its provider (a free call). */
export async function pickModels({ provider, key }: SavedKey, fresh = false): Promise<string[]> {
  const cacheKey = `${MODELS_STORAGE}:${provider}`;
  if (!fresh) {
    try {
      const cached = window.sessionStorage.getItem(cacheKey);
      if (cached) return JSON.parse(cached);
    } catch {}
  }
  const order = await api[provider].pickModels(key);
  try {
    window.sessionStorage.setItem(cacheKey, JSON.stringify(order));
  } catch {}
  return order;
}

/** Ask the visitor's model for JSON matching `schema`. Returns the answer and the model that gave it. */
export async function generateJson(saved: SavedKey, prompt: string, schema: object): Promise<{ result: unknown; model: string }> {
  const models = await pickModels(saved);
  return api[saved.provider].generateJson(saved.key, models, prompt, schema);
}
