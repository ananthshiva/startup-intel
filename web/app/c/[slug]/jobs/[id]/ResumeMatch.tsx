"use client";

import { useEffect, useState } from "react";
import type { Skill } from "@/lib/db";
import { loadResume, matchSkill, type StoredResume } from "@/lib/resume";

export default function ResumeMatch({ skills }: { skills: Skill[] }) {
  const [resume, setResume] = useState<StoredResume | null | undefined>(undefined);

  useEffect(() => {
    const update = () => setResume(loadResume());
    update();
    window.addEventListener("si-resume-changed", update);
    window.addEventListener("storage", update);
    return () => {
      window.removeEventListener("si-resume-changed", update);
      window.removeEventListener("storage", update);
    };
  }, []);

  if (resume === undefined) return null;
  if (!resume)
    return (
      <section>
        <h2>Compare with your resume</h2>
        <p>
          <a href="/resume">Add your resume</a> once to see which of these skills you already show, which are missing,
          and where in your resume each one appears. It stays in this browser and is never uploaded.
        </p>
      </section>
    );

  const matches = skills.map((s) => ({ ...matchSkill(s.name, resume.text), skill: s }));
  const have = matches.filter((m) => m.found);
  const missingRequired = matches.filter((m) => !m.found && m.skill.importance === "required");
  const missingPreferred = matches.filter((m) => !m.found && m.skill.importance === "preferred");
  const buildable = missingRequired.filter((m) => ["technical", "tool", "analytical"].includes(m.skill.category)).slice(0, 3);

  return (
    <section>
      <h2>Compare with your resume</h2>
      <p className="muted small">
        Matched against {resume.fileName}, in this browser only. It checks for the skill&apos;s words in your resume, so
        it can miss skills you describe differently. <a href="/resume">Change or remove</a>
      </p>
      <h3>
        Skills your resume already shows ({have.length} of {skills.length})
      </h3>
      {have.length ? (
        <ul className="bullets">
          {have.map((m) => (
            <li key={m.name}>
              <strong>{m.name}</strong>
              {m.line && <div className="muted small">Your resume: &ldquo;{m.line.slice(0, 160)}&rdquo;</div>}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">None found by name. If you do have them, use the posting&apos;s wording in your resume.</p>
      )}
      {missingRequired.length > 0 && (
        <>
          <h3>Required skills not found in your resume</h3>
          <ul className="bullets">
            {missingRequired.map((m) => (
              <li key={m.name}>
                {m.name}
                <span className="muted small"> · if you have it, add it in the posting&apos;s words; if not, don&apos;t</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {missingPreferred.length > 0 && (
        <>
          <h3>Nice-to-have skills not found</h3>
          <p>{missingPreferred.map((m) => m.name).join(", ")}</p>
        </>
      )}
      {buildable.length > 0 && (
        <>
          <h3>Projects you could build</h3>
          <ul className="bullets">
            {buildable.map((m) => (
              <li key={m.name}>
                A small project that uses {m.name}, ideally on a problem like the ones this role describes. Add it only
                once it&apos;s done.
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
