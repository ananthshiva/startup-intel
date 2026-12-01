export const DEFAULT_SITE = "https://startup-intel-hazel.vercel.app";

export async function getSettings() {
  const s = await chrome.storage.local.get(["site", "resume"]);
  return { site: (s.site || DEFAULT_SITE).replace(/\/+$/, ""), resume: s.resume || null };
}
