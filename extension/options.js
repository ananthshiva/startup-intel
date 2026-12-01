import { DEFAULT_SITE, getSettings } from "./lib/settings.js";

const $ = (id) => document.getElementById(id);
const s = await getSettings();
$("site").value = s.site;
// Earlier versions kept a resume here; remove it.
chrome.storage.local.remove("resume");

$("saveSite").onclick = async () => {
  const v = $("site").value.trim().replace(/\/+$/, "") || DEFAULT_SITE;
  await chrome.storage.local.set({ site: v });
  $("site").value = v;
  $("status").textContent = "Saved.";
};
