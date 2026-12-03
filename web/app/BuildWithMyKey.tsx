"use client";

// Run one piece of AI work with the visitor's own AI key (Anthropic, OpenAI
// or Gemini), from this browser, and send only the answer to us for checking.
// See lib/ai-key.ts.

import { useCallback, useEffect, useRef, useState } from "react";
import { PROVIDERS, type SavedKey, generateJson, loadKey } from "@/lib/ai-key";
import { FUNDING_SCHEMA, JOB_SCHEMA, PROFILE_SCHEMA, jobPrompt } from "@/lib/ai-prompts";

type Task =
  | { kind: "profile"; slug: string }
  | { kind: "funding"; slug: string }
  | { kind: "job_analysis"; jobId: number; title: string; description: string; page: string };

type Phase =
  | { at: "idle" }
  | { at: "working"; step: string }
  | { at: "done"; ok: boolean; text: string };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

const doneKey = (t: Task) => `si_byok_sent:${t.kind}:${t.kind === "job_analysis" ? t.jobId : t.slug}`;

export default function BuildWithMyKey({
  task,
  label,
  autoStart = false,
  reload = true,
}: {
  task: Task;
  label: string;
  autoStart?: boolean;
  reload?: boolean; // reload the page once the result is published, to show it
}) {
  const [key, setKey] = useState<SavedKey | null | undefined>(undefined);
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
      let urls: string[] | null = null;
      if (task.kind === "funding") {
        setPhase({ at: "working", step: "Reading its funding headlines…" });
        const res = await fetch(`/api/ai/funding-task?slug=${encodeURIComponent(task.slug)}`);
        const t = await res.json();
        if (!res.ok) throw new Error(t.error ?? "Couldn't read the funding headlines.");
        if (t.none) {
          setPhase({ at: "done", ok: true, text: "No funding headlines to read yet." });
          return;
        }
        prompt = t.prompt;
        schema = FUNDING_SCHEMA;
        urls = t.urls;
      } else if (task.kind === "profile") {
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
      setPhase({ at: "working", step: `Asking ${PROVIDERS[key.provider].name} with your key…` });
      const answer = await generateJson(key, prompt, schema);
      const model = answer.model;
      // Funding answers number the headlines; send which URL each number was.
      const result = urls ? { ...(answer.result as object), urls } : answer.result;

      setPhase({ at: "working", step: "Checking every quote against the source…" });
      const target = task.kind === "job_analysis" ? { job_id: task.jobId } : { slug: task.slug };
      const sent = await fetch("/api/ai/contribute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: task.kind, ...target, model, result }),
      });
      const { id, error } = await sent.json();
      if (!sent.ok) throw new Error(error ?? "Couldn't send the result.");
      try {
        window.sessionStorage.setItem(doneKey(task), id); // don't auto-run it again in this tab
      } catch {}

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
            } and ${s.kept === 1 ? "is" : "are"} now public for everyone.${reload ? " Reloading…" : ""}`,
          });
          if (!reload) return;
          await sleep(2500);
          // Let any other run on this page (profile and funding run side by side) finish first.
          while (document.querySelector("[data-byok-busy]")) await sleep(2000);
          window.location.reload();
        } else setPhase({ at: "done", ok: s.status === "skipped", text: s.note ?? "Nothing was published." });
        return;
      }
      setPhase({ at: "done", ok: true, text: "Still in the checking queue. It will appear here once it passes; check back later." });
    } catch (e) {
      setPhase({ at: "done", ok: false, text: e instanceof Error ? e.message : "Something went wrong." });
    } finally {
      started.current = false;
    }
  }, [key, task]);

  useEffect(() => {
    let sent = false;
    try {
      sent = Boolean(window.sessionStorage.getItem(doneKey(task)));
    } catch {}
    if (autoStart && key && !sent) run();
  }, [autoStart, key, run]);

  if (key === undefined) return null;
  if (!key)
    return (
      <p className="muted small">
        Have a Claude, GPT or Gemini API key? <a href="/ai-key">Add it</a> to {label.toLowerCase()} now instead of
        waiting for our daily run.
      </p>
    );
  return (
    <div className="byok">
      {phase.at === "idle" && (
        <>
          <button className="button" onClick={run}>
            {label} with your {PROVIDERS[key.provider].name} key
          </button>
          <p className="muted small">
            {PROVIDERS[key.provider].free
              ? "Uses one request from your key's free quota."
              : "Uses one request on your account, usually a few cents."}{" "}
            Your key goes only to {PROVIDERS[key.provider].company}; we receive the answer, check every quote against the
            source ourselves, and publish only what passes.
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
      {phase.at === "done" && !phase.ok && (
        <button className="apply" onClick={run}>
          Try again
        </button>
      )}
    </div>
  );
}
