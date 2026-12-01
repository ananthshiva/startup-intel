export const DEFAULT_SITE = "https://startup-intel-web.vercel.app";

export async function getSettings() {
  const s = await chrome.storage.local.get(["site"]);
  return { site: (s.site || DEFAULT_SITE).replace(/\/+$/, "") };
}
