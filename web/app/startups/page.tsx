import type { Metadata } from "next";
import directory from "@/lib/directory.json";
import { Directory, type DirectoryItem } from "./Directory";

export const metadata: Metadata = {
  title: "More Indian startups",
  description: "Indian startups we found but don't track jobs for yet, with a link to each one's own careers page.",
};

export default function Startups() {
  const items = directory as DirectoryItem[];
  return (
    <>
      <h1>More Indian startups</h1>
      <p className="lead">
        {items.length.toLocaleString("en-IN")} startups we don&apos;t sync jobs for yet, many of them early-stage. Each
        links to the company&apos;s own careers page or website. Found through Y Combinator&apos;s directory, investor
        portfolios and public knowledge, and checked against the company&apos;s own site.
      </p>
      <Directory items={items} />
    </>
  );
}
