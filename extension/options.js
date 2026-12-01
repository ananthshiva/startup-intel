import { DEFAULT_SITE, getSettings } from "./lib/settings.js";

const $ = (id) => document.getElementById(id);
const say = (t) => { $("status").textContent = t; };

const s = await getSettings();
$("resume").value = s.resume?.text ?? "";
$("site").value = s.site;
if (s.resume) say(`Saved ${new Date(s.resume.savedAt).toLocaleString()}`);

$("save").onclick = async () => {
  const text = $("resume").value.trim();
  if (!text) return say("Nothing to save.");
  await chrome.storage.local.set({ resume: { text, savedAt: new Date().toISOString() } });
  say("Saved in this browser.");
};
$("clear").onclick = async () => {
  await chrome.storage.local.remove("resume");
  $("resume").value = "";
  say("Removed.");
};
$("saveSite").onclick = async () => {
  const v = $("site").value.trim().replace(/\/+$/, "") || DEFAULT_SITE;
  await chrome.storage.local.set({ site: v });
  $("site").value = v;
};
