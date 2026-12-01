import type { Metadata } from "next";
import ResumeUpload from "./ResumeUpload";

export const metadata: Metadata = { title: "Your resume" };

export default function ResumePage() {
  return (
    <article>
      <h1>Your resume</h1>
      <p className="lead">
        Add your resume once, and every role page will show which of its skills your resume already shows and which
        are missing.
      </p>
      <p className="muted small">
        Your resume is read and kept in this browser only. It is never uploaded to any server, and you can remove it at
        any time.
      </p>
      <ResumeUpload />
    </article>
  );
}
