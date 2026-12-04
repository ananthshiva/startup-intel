"use client";

import { useEffect, useState } from "react";
import { PROVIDERS, type SavedKey, loadKey } from "@/lib/ai-key";

// Tells the processor that this browser will build the AI profile with its own
// AI key, so ours isn't spent on it. Only the fact is sent, never the key.
export default function OwnKeyField() {
  const [saved, setSaved] = useState<SavedKey | null>(null);
  useEffect(() => setSaved(loadKey()), []);
  if (!saved) return null;
  return (
    <>
      <input type="hidden" name="own_key" value="1" />
      <p className="muted small">
        Your {PROVIDERS[saved.provider].name} key will build the full profile and read its funding news from the next page, in this browser. <a href="/ai-key">Change</a>
      </p>
    </>
  );
}
