import type { Metadata } from "next";
import { tracked } from "@/lib/tracked";
import { Directory } from "./Directory";

export const metadata: Metadata = {
  title: "Indian startups by city and sector",
  description: "Every Indian startup we track, by city and sector, with a link to its company brief and careers page.",
};

export default function Startups() {
  return (
    <>
      <h1>Startups by city and sector</h1>
      <p className="lead">
        All {tracked.length.toLocaleString("en-IN")} startups we track, many of them early-stage. Each name opens its
        company brief; the link on the right goes to the company&apos;s own careers page. Found through Y Combinator&apos;s
        directory, investor portfolios and public knowledge, and checked against the company&apos;s own site.
      </p>
      <Directory items={tracked} />
    </>
  );
}
