import type { Label as L } from "@/lib/db";

const TEXT: Record<L, { name: string; help: string }> = {
  verified: { name: "Verified", help: "Stated in an official record or by the company itself" },
  reported: { name: "Reported", help: "Stated by a credible third party, not confirmed by the company" },
  estimate: { name: "Estimate", help: "Derived from other data; the method is shown" },
  unavailable: { name: "Unavailable", help: "Searched and not found" },
};

export function Label({ label }: { label: L }) {
  const t = TEXT[label];
  return (
    <span className={`label label-${label}`} title={t.help}>
      {t.name}
    </span>
  );
}

export function Legend() {
  return (
    <p className="legend">
      {(Object.keys(TEXT) as L[]).map((k) => (
        <span key={k}>
          <Label label={k} /> {TEXT[k].help}
        </span>
      ))}
    </p>
  );
}
