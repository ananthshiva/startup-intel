"use client";

import { useEffect, useState } from "react";
import { clearKey, loadKey, pickModels, saveKey } from "@/lib/gemini";

export default function KeySettings() {
  const [saved, setSaved] = useState<string | null | undefined>(undefined);
  const [draft, setDraft] = useState("");
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => setSaved(loadKey()), []);

  async function save() {
    const key = draft.trim();
    if (!key) return;
    setBusy(true);
    setStatus(null);
    try {
      window.sessionStorage.removeItem("si_gemini_models_v1");
      const models = await pickModels(key); // checks the key with Google, from this browser
      saveKey(key);
      setSaved(key);
      setDraft("");
      setStatus({ ok: true, text: `Saved. Your key works with ${models[0]}.` });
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
          A key ending in <code>…{saved.slice(-4)}</code> is saved in this browser.{" "}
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
        {saved ? "Replace it" : "Gemini API key"}
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="AIza…"
        />
      </label>
      <button className="button" disabled={busy || !draft.trim()} onClick={save}>
        {busy ? "Checking with Google…" : "Check and save"}
      </button>
      {status && <p className={status.ok ? "muted" : "warn"}>{status.text}</p>}
    </div>
  );
}
