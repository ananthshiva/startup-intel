import type { Metadata } from "next";
import { finishedSlugs } from "@/lib/db";
import { tracked } from "@/lib/tracked";
import { Directory } from "./Directory";

export const metadata: Metadata = {
  title: "Indian startups by city and sector",
  description: "Every Indian startup we track, by city and sector, with a link to its company brief and careers page.",
};

export const revalidate = 600;

export default async function Startups() {
  // Only startups whose full intel run has finished are listed; null means runs can't be read yet.
  const finished = await finishedSlugs().catch(() => null);
  const items = finished ? tracked.filter((x) => finished.has(x.l)) : tracked;
  return (
    <div className="wide">
      <h1>Startups by city and sector</h1>
      <p className="lead">
        {finished
          ? `The ${items.length.toLocaleString("en-IN")} startups whose intel we have fully gathered, many of them early-stage; more are added each day.`
          : `All ${items.length.toLocaleString("en-IN")} startups we track, many of them early-stage.`} Each name opens its
        company brief; the link on the right goes to the company&apos;s own careers page. Found through Y Combinator&apos;s
        directory, investor portfolios and public knowledge, and checked against the company&apos;s own site.
      </p>
      <Directory items={items} />
    </div>
  );
}
