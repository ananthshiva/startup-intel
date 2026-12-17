"use client";

import { useEffect } from "react";

// Reload the page every few seconds.
export default function Refresh({ seconds }: { seconds: number }) {
  useEffect(() => {
    const t = setInterval(() => {
      window.location.reload();
    }, seconds * 1000);
    return () => clearInterval(t);
  }, [seconds]);
  return null;
}
