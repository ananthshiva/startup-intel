"use client";

// Run one piece of AI work with the visitor's own Gemini key, from this
// browser, and send only the answer to us for checking. See lib/gemini.ts.

import { useCallback, useEffect, useRef, useState } from "react";
import { generateJson, loadKey } from "@/lib/gemini";
import { JOB_SCHEMA, PROFILE_SCHEMA, jobPrompt } from "@/lib/ai-prompts";

type Task =
  | { kind: "profile"; slug: string }
  | { kind: "job_analysis"; jobId: number; title: string; description: string; page: string };

type Phase =
  | { at: "idle" }
  | { at: "working"; step: string }
  | { at: "done"; ok: boolean; text: string };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function BuildWithMyKey({ task, label, autoStart = false }: { task: Task; label: string; autoStart?: boolean }) {
  const [key, setKey] = useState<string | null | undefined>(undefined);
  const [phase, setPhase] = useState<Phase>({ at: "idle" });
  const started = useRef(false);

  useEffect(() => {
    const update = () => setKey(loadKey());
    update();
    window.addEventListener("si-key-changed", update);
    window.addEventListener("storage", update);
    return () => {
      window.removeEventListener("si-key-changed", update);
      window.removeEventListener("storage", update);
    };
  }, []);

  const run = useCallback(async () => {
    if (!key || started.current) return;
    started.current = true;
    try {
      let prompt: string, schema: object;
      if (task.kind === "profile") {
        setPhase({ at: "working", step: "Reading the company's own pages…" });
        const res = await fetch(`/api/ai/profile-task?slug=${encodeURIComponent(task.slug)}`);
        const t = await res.json();
        if (!res.ok) throw new Error(t.error ?? "Couldn't read the company's pages.");
        if (t.fresh) {
          setPhase({ at: "done", ok: true, text: "This profile was built recently, so there's nothing to do." });
          return;
        }
        prompt = t.prompt;
        schema = PROFILE_SCHEMA;
      } else {
        prompt = jobPrompt(task.title, task.description);
        schema = JOB_SCHEMA;
      }
      setPhase({ at: "working", step: "Asking Gemini with your key…" });
      const { result, model } = await generateJson(key, prompt, schema);

      setPhase({ at: "working", step: "Checking every quote against the source…" });
      const target = task.kind === "profile" ? { slug: task.slug } : { job_id: task.jobId };
      const sent = await fetch("/api/ai/contribute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: task.kind, ...target, model, result }),
      });
      const { id, error } = await sent.json();
      if (!sent.ok) throw new Error(error ?? "Couldn't send the result.");

      const page = task.kind === "job_analysis" ? `&page=${encodeURIComponent(task.page)}` : "";
      for (let i = 0; i < 60; i++) {
        await sleep(i < 6 ? 10000 : 20000);
        const s = await fetch(`/api/ai/contribute?id=${id}${page}`).then((r) => r.json()).catch(() => null);
        if (!s || s.status === "pending") continue;
        if (s.status === "accepted") {
          setPhase({
            at: "done",
            ok: true,
            text: `Done. ${s.kept} item${s.kept === 1 ? "" : "s"} passed the quote check${
              s.rejected ? ` (${s.rejected} didn't and ${s.rejected === 1 ? "was" : "were"} dropped)` : ""
            } and ${s.kept === 1 ? "is" : "are"} now public for everyone. Reloading…`,
          });
          await sleep(2500);
          window.location.reload();
        } else setPhase({ at: "done", ok: s.status === "skipped", text: s.note ?? "Nothing was published." });
        return;
      }
      setPhase({ at: "done", ok: true, text: "Still in the checking queue. It will appear here once it passes; check back later." });
    } catch (e) {
      setPhase({ at: "done", ok: false, text: e instanceof Error ? e.message : "Something went wrong." });
      started.current = false;
    }
  }, [key, task]);

  useEffect(() => {
    if (autoStart && key) run();
  }, [autoStart, key, run]);

  if (key === undefined) return null;
  if (!key)
    return (
      <p className="muted small">
        Have a free Gemini API key? <a href="/ai-key">Add it</a> to {label.toLowerCase()} now instead of waiting for
        our daily run.
      </p>
    );
  return (
    <div className="byok">
      {phase.at === "idle" && (
        <>
          <button className="button" onClick={run}>
            {label} with your Gemini key
          </button>
          <p className="muted small">
            Uses one request from your key&apos;s free quota. Your key goes only to Google; we receive the answer, check
            every quote against the source ourselves, and publish only what passes.
          </p>
        </>
      )}
      {phase.at === "working" && (
        <p aria-live="polite" data-byok-busy>
          {phase.step}
        </p>
      )}
      {phase.at === "done" && (
        <p className={phase.ok ? "muted" : "warn"} aria-live="polite">
          {phase.text}
        </p>
      )}
    </div>
  );
}
