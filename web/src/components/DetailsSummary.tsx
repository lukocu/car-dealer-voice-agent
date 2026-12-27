import type { DetailsSummary as Summary } from "../conversation/screen.ts";

/** Nie ma przycisku zgody, bo klient zgadza się głosem. */
export function DetailsSummary({ summary, saved }: { summary: Summary; saved: boolean }) {
  return (
    <section className={saved ? "details details--saved" : "details"} aria-labelledby="details-title">
      <h2 id="details-title" className="details__title">
        {saved && (
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="m5 12.5 4.5 4.5L19 7.5" />
          </svg>
        )}
        {summary.title}
      </h2>
      <dl className="details__rows">
        {summary.rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {summary.hint && <p className="details__hint">{summary.hint}</p>}
    </section>
  );
}
