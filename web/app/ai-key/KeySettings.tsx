"use client";

import { useEffect, useState } from "react";
import { PROVIDERS, type Provider, type SavedKey, clearKey, detectProvider, loadKey, pickModels, saveKey } from "@/lib/ai-key";

const ORDER: Provider[] = ["anthropic", "openai", "gemini"];

export default function KeySettings() {
  const [saved, setSaved] = useState<SavedKey | null | undefined>(undefined);
  const [draft, setDraft] = useState("");
  const [chosen, setChosen] = useState<Provider | null>(null); // the visitor's pick; null = go by the key's prefix
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => setSaved(loadKey()), []);

  const detected = detectProvider(draft);
  const provider = chosen ?? detected;

  async function save() {
    const key = draft.trim();
    if (!key || !provider) return;
    setBusy(true);
    setStatus(null);
    try {
      const models = await pickModels({ provider, key }, true); // checks the key with its provider, from this browser
      saveKey({ provider, key });
      setSaved({ provider, key });
      setDraft("");
      setChosen(null);
      setStatus({ ok: true, text: `Saved. Your ${PROVIDERS[provider].company} key works with ${models[0]}.` });
    } catch (e) {
      setStatus({ ok: false, text: e instanceof Error ? e.message : "Couldn't check the key." });
    } finally {
      setBusy(false);
    }
  }

  if (saved === undefined) return null;
  return (
    <div className="add-form">
      {saved ? (
        <p>
          A {PROVIDERS[saved.provider].company} key ending in <code>…{saved.key.slice(-4)}</code> is saved in this
          browser.{" "}
          <button
            className="apply"
            onClick={() => {
              clearKey();
              setSaved(null);
              setStatus({ ok: true, text: "Removed from this browser." });
            }}
          >
            Remove it
          </button>
        </p>
      ) : null}
      <label>
        {saved ? "Replace it" : "API key"}
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="sk-ant-…, sk-… or AIza…"
        />
      </label>
      <fieldset className="provider-pick">
        <legend className="small">
          {draft.trim() && detected && !chosen
            ? `Looks like ${PROVIDERS[detected].company} ${PROVIDERS[detected].name}. Change it if that's wrong.`
            : draft.trim() && !provider
              ? "We can't tell whose key this is. Pick the provider."
              : "Provider (picked for you from the key)"}
        </legend>
        {ORDER.map((p) => (
          <label key={p} className="small">
            <input type="radio" name="provider" value={p} checked={provider === p} onChange={() => setChosen(p)} />{" "}
            {PROVIDERS[p].company} ({PROVIDERS[p].name})
          </label>
        ))}
      </fieldset>
      <button className="button" disabled={busy || !draft.trim() || !provider} onClick={save}>
        {busy && provider ? `Checking with ${PROVIDERS[provider].company}…` : "Check and save"}
      </button>
      {status && <p className={status.ok ? "muted" : "warn"}>{status.text}</p>}
    </div>
  );
}
