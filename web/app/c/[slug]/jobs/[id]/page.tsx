import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { getJob } from "@/lib/db";
import { Label } from "../../../../Label";
import { highlights, resumeTips } from "./advice";
import ResumeMatch from "./ResumeMatch";
import BuildWithMyKey from "../../../../BuildWithMyKey";
import { describeModel } from "@/lib/ai-profile";

export const revalidate = 600;

type Props = { params: Promise<{ slug: string; id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug, id } = await params;
  const data = await getJob(slug, id);
  return { title: data ? `${data.job.title} at ${data.company.name}: application intelligence` : "Not found" };
}

export default async function JobPage({ params }: Props) {
  const { slug, id } = await params;
  const data = await getJob(slug, id);
  if (!data) notFound();
  const { company, job } = data;
  const a = job.job_analyses;
  const required = a?.skills.filter((s) => s.importance === "required") ?? [];
  const preferred = a?.skills.filter((s) => s.importance === "preferred") ?? [];

  return (
    <article>
      <p className="muted small">
        <a href={`/c/${company.slug}`}>← {company.name} brief</a>
      </p>
      <p className="muted small">Application intelligence</p>
      <h1>{job.title}</h1>
      <p>
        {company.name}
        {job.location ? ` · ${job.location}` : ""}
        {job.employment_type ? ` · ${job.employment_type}` : ""}
        {job.compensation ? ` · ${job.compensation}` : ""}
      </p>
      {job.closed_at ? (
        <p className="warn">This role is no longer on the company&apos;s job board.</p>
      ) : (
        <p>
          <a className="button" href={job.apply_url} rel="noopener" target="_blank">
            Apply on the company&apos;s site ↗
          </a>
        </p>
      )}

      {!a ? (
        <section>
          <p className="muted">This posting hasn&apos;t been analysed yet. New postings are analysed each morning.</p>
          {!job.closed_at && job.description_text && (
            <BuildWithMyKey
              task={{
                kind: "job_analysis",
                jobId: job.id,
                title: job.title,
                description: job.description_text,
                page: `/c/${company.slug}/jobs/${job.id}`,
              }}
              label="Analyse it"
            />
          )}
        </section>
      ) : (
        <>
          <section>
            <h2>Skills the company is looking for</h2>
            {a.skills.length === 0 && (
              <p>
                <Label label="unavailable" /> <span className="muted">The posting doesn&apos;t name specific skills.</span>
              </p>
            )}
            {[
              ["Required", required],
              ["Nice to have", preferred],
            ].map(([title, skills]) =>
              (skills as typeof required).length ? (
                <div key={title as string}>
                  <h3>{title as string}</h3>
                  <ul className="skills">
                    {(skills as typeof required).map((s) => (
                      <li key={s.name}>
                        <details>
                          <summary>{s.name}</summary>
                          <blockquote>&ldquo;{s.quote}&rdquo;</blockquote>
                        </details>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null,
            )}
            {a.experience && (
              <>
                <h3>Experience asked for</h3>
                <details>
                  <summary>{a.experience.text}</summary>
                  <blockquote>&ldquo;{a.experience.quote}&rdquo;</blockquote>
                </details>
              </>
            )}
            {a.responsibilities.length > 0 && (
              <>
                <h3>What you&apos;d do</h3>
                <ul className="bullets">
                  {a.responsibilities.map((r) => (
                    <li key={r.text}>{r.text}</li>
                  ))}
                </ul>
              </>
            )}
            <p className="muted small">
              <Label label="verified" /> Taken from the posting by {describeModel(a.model).model}
              {describeModel(a.model).visitor ? ", run with a visitor's own Gemini key" : ""}. Tap a skill to see the
              exact words it came from.
            </p>
          </section>

          <ResumeMatch skills={a.skills} />

          <section>
            <h2>What you could highlight in your resume</h2>
            <ul className="bullets">
              {highlights(a).map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          </section>

          <section>
            <h2>Suggested resume improvements</h2>
            <p className="muted small">Illustrative suggestions. Only include what is true for you.</p>
            <ul className="bullets">
              {resumeTips(a).map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          </section>
        </>
      )}

      <section>
        <h2>Original job posting</h2>
        <p>
          <a href={job.posting_url} rel="noopener" target="_blank">
            View on the company&apos;s job board ↗
          </a>
        </p>
        {job.description_text && (
          <details>
            <summary>Show the full posting text</summary>
            <div className="posting">{job.description_text}</div>
          </details>
        )}
        {!job.description_text && job.closed_at && (
          <p className="muted small">We remove the posting text a month after a role closes.</p>
        )}
      </section>
    </article>
  );
}
