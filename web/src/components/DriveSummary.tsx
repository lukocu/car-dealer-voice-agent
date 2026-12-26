import type { DriveSummary as Summary } from "../conversation/screen.ts";

/** Nie ma przycisku zgody, bo klient zgadza się głosem. */
export function DriveSummary({ summary, saved }: { summary: Summary; saved: boolean }) {
  return (
    <section className={saved ? "drive drive--saved" : "drive"} aria-labelledby="drive-title">
      <h2 id="drive-title" className="drive__title">
        {saved && (
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="m5 12.5 4.5 4.5L19 7.5" />
          </svg>
        )}
        {summary.title}
      </h2>
      <dl className="drive__rows">
        {summary.rows.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {summary.hint && <p className="drive__hint">{summary.hint}</p>}
    </section>
  );
}
