import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getRequest } from "@/lib/db";
import BuildWithMyKey from "../../BuildWithMyKey";
import Refresh from "./Refresh";

export const metadata: Metadata = { title: "Adding a company" };
export const dynamic = "force-dynamic";

type Props = { params: Promise<{ id: string }> };

export default async function RequestPage({ params }: Props) {
  let r;
  try {
    r = await getRequest((await params).id);
  } catch (e) {
    console.error(e);
    return (
      <article>
        <h1>We can&apos;t show this request right now</h1>
        <p className="muted">The request list isn&apos;t reachable. Please try again in a few minutes.</p>
      </article>
    );
  }
  if (!r) notFound();
  const brief = r.company_slug ? `/c/${r.company_slug}` : null;
  const role = brief && r.role_job_id ? `${brief}/jobs/${r.role_job_id}` : null;

  return (
    <article>
      {r.status === "pending" && <meta httpEquiv="refresh" content="15" />}
      <p className="eyebrow">Add a company</p>
      <h1>{r.company_name}</h1>
      {r.role_title && <p className="muted">Role: {r.role_title}</p>}
      <section>
        {r.status === "pending" && (
          <>
            <h2>Working on it</h2>
            <p>
              We&apos;re checking the company and building its brief. This usually takes a few minutes. This page
              refreshes itself, so you can leave it open or come back later from the same link.
            </p>
          </>
        )}
        {(r.status === "added" || r.status === "exists") && (
          <>
            <h2>{r.status === "added" ? `${r.company_name} is now on startup-intel` : `${r.company_name} was already on startup-intel`}</h2>
            {r.note?.endsWith("Roles are still loading.") && <Refresh seconds={20} />}
            {role ? (
              <p>We found this role on the company&apos;s own job board.</p>
            ) : r.role_title ? (
              <p className="muted">We didn&apos;t find this role on a public job board the company runs, so it isn&apos;t listed.</p>
            ) : null}
            {r.note && <p className="muted small">{r.note}</p>}
            {r.company_slug && (
              <BuildWithMyKey
                task={{ kind: "profile", slug: r.company_slug }}
                label="Build the full profile"
                autoStart={r.status === "added"}
                reload={false}
              />
            )}
            {r.company_slug && (
              <BuildWithMyKey
                task={{ kind: "funding", slug: r.company_slug }}
                label="Read its funding news"
                autoStart={r.status === "added"}
                reload={false}
              />
            )}
            <p style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              {role && <a className="button" href={role}>Open the role</a>}
              {brief && <a className={role ? "apply" : "button"} href={brief}>Open the company brief</a>}
            </p>
          </>
        )}
        {r.status === "no_website" && (
          <>
            <h2>We couldn&apos;t find the company&apos;s website</h2>
            <p>{r.note ?? "Without its own website we can't build a sourced brief."} You can add it again with the website filled in.</p>
            <a className="button" href={`/add?company=${encodeURIComponent(r.company_name)}&title=${encodeURIComponent(r.role_title ?? "")}`}>Try again with the website</a>
          </>
        )}
        {r.status === "not_a_fit" && (
          <>
            <h2>This doesn&apos;t look like a startup we cover</h2>
            <p>{r.note}</p>
            <p className="muted small">
              startup-intel covers young, independent companies based in India or hiring here. If this record is wrong,
              tell us on GitHub.
            </p>
          </>
        )}
        {r.status === "failed" && (
          <>
            <h2>Something went wrong</h2>
            <p className="muted">{r.note ?? "We couldn't add this company."}</p>
          </>
        )}
      </section>
    </article>
  );
}
