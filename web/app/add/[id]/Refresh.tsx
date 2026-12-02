"use client";

import { useEffect } from "react";

// Reload the page every few seconds, except while a "with your Gemini key"
// run is in progress on it (a reload would throw that run away).
export default function Refresh({ seconds }: { seconds: number }) {
  useEffect(() => {
    const t = setInterval(() => {
      if (!document.querySelector("[data-byok-busy]")) window.location.reload();
    }, seconds * 1000);
    return () => clearInterval(t);
  }, [seconds]);
  return null;
}
