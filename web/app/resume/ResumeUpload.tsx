"use client";

import { useEffect, useState } from "react";
import { clearResume, loadResume, pdfToText, saveResume, type StoredResume } from "@/lib/resume";

export default function ResumeUpload() {
  const [resume, setResume] = useState<StoredResume | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paste, setPaste] = useState("");

  useEffect(() => setResume(loadResume()), []);

  async function onFile(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const text = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf") ? await pdfToText(file) : await file.text();
      if (text.trim().length < 100)
        throw new Error("Couldn't read much text from that file. If it's a scanned PDF, paste the text below instead.");
      const r = { text, fileName: file.name, savedAt: new Date().toISOString() };
      saveResume(r);
      setResume(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  function onPaste() {
    if (paste.trim().length < 100) return setError("That looks too short to be a resume.");
    const r = { text: paste, fileName: "pasted text", savedAt: new Date().toISOString() };
    saveResume(r);
    setResume(r);
    setPaste("");
    setError(null);
  }

  return (
    <>
      {resume ? (
        <section>
          <h2>Saved in this browser</h2>
          <p>
            {resume.fileName} · {resume.text.split(/\s+/).length} words · added{" "}
            {new Date(resume.savedAt).toLocaleDateString("en-IN")}
          </p>
          <details>
            <summary>Show the text we read</summary>
            <div className="posting">{resume.text}</div>
          </details>
          <p>
            <button className="button" onClick={() => (clearResume(), setResume(null))}>
              Remove my resume
            </button>
          </p>
        </section>
      ) : null}
      <section>
        <h2>{resume ? "Replace it" : "Add your resume"}</h2>
        <p>
          <input type="file" accept=".pdf,.txt,.md" disabled={busy} onChange={(e) => onFile(e.target.files?.[0])} />
        </p>
        {busy && <p className="muted">Reading…</p>}
        <p className="muted small">PDF or plain text. Or paste the text:</p>
        <textarea rows={8} style={{ width: "100%" }} value={paste} onChange={(e) => setPaste(e.target.value)} />
        <p>
          <button className="button" onClick={onPaste} disabled={!paste.trim()}>
            Use pasted text
          </button>
        </p>
        {error && <p className="warn">{error}</p>}
      </section>
    </>
  );
}
