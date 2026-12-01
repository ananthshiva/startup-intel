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

// Compact by default: the four badges, with their meanings one tap away.
export function Legend() {
  const keys = Object.keys(TEXT) as L[];
  return (
    <details className="legend">
      <summary>
        {keys.map((k) => (
          <Label key={k} label={k} />
        ))}
        <span className="hint">What these labels mean</span>
      </summary>
      <dl>
        {keys.map((k) => (
          <div key={k} style={{ display: "contents" }}>
            <dt>
              <Label label={k} />
            </dt>
            <dd>{TEXT[k].help}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
