// Resume handling that never leaves the browser. The text is kept in
// localStorage on this device only; nothing is sent to any server.

export const STORAGE_KEY = "si_resume_v1";

export type StoredResume = { text: string; fileName: string; savedAt: string };

export function loadResume(): StoredResume | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as StoredResume) : null;
  } catch {
    return null;
  }
}

export function saveResume(r: StoredResume) {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(r));
  window.dispatchEvent(new Event("si-resume-changed"));
}

export function clearResume() {
  window.localStorage.removeItem(STORAGE_KEY);
  window.dispatchEvent(new Event("si-resume-changed"));
}

export async function pdfToText(file: File): Promise<string> {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
  const doc = await pdfjs.getDocument({ data: await file.arrayBuffer() }).promise;
  const pages: string[] = [];
  for (let i = 1; i <= doc.numPages; i++) {
    const page = await doc.getPage(i);
    const content = await page.getTextContent();
    let line = "";
    const lines: string[] = [];
    for (const item of content.items) {
      if (!("str" in item)) continue;
      line += item.str;
      if (item.hasEOL) {
        lines.push(line);
        line = "";
      } else line += " ";
    }
    if (line.trim()) lines.push(line);
    pages.push(lines.join("\n"));
  }
  return pages.join("\n");
}

// ---- Matching -------------------------------------------------------------

const STOP = new Set(["and", "or", "of", "the", "in", "to", "with", "for", "a", "an", "skills", "skill",
  "experience", "knowledge", "strong", "good", "excellent", "ability", "proficiency", "understanding",
  "programming", "tools", "concepts", "fundamentals", "working", "hands-on", "basic", "advanced"]);

const norm = (s: string) => s.toLowerCase().replace(/[‘’]/g, "'").replace(/\s+/g, " ");

// Words that make up a skill name, minus filler ("Strong SQL skills" -> ["sql"]).
export function skillWords(name: string): string[] {
  return (norm(name).match(/[a-z0-9+#.]+/g) ?? [])
    .map((w) => w.replace(/^\.+|\.+$/g, ""))
    .filter((w) => w && !STOP.has(w) && (w.length > 1 || w === "c" || w === "r"));
}

function hasWord(text: string, w: string): boolean {
  const esc = w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(`(^|[^a-z0-9+#])${esc}(s|es)?([^a-z0-9+#]|$)`).test(text);
}

export type SkillMatch = { name: string; found: boolean; line: string | null };

// A skill counts as present only if every meaningful word of its name is in
// the resume. When found, we return the resume line that mentions it, so the
// reader sees exactly why, and can judge it themselves.
export function matchSkill(name: string, resumeText: string): SkillMatch {
  const words = skillWords(name);
  const text = norm(resumeText);
  if (!words.length) return { name, found: false, line: null };
  const found = words.every((w) => hasWord(text, w));
  if (!found) return { name, found, line: null };
  const lines = resumeText.split("\n").map((l) => l.trim()).filter(Boolean);
  const line = lines.find((l) => words.every((w) => hasWord(norm(l), w))) ?? lines.find((l) => hasWord(norm(l), words[0])) ?? null;
  return { name, found, line };
}
