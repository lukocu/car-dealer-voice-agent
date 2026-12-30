import type { ReactNode } from "react";

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="section">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

export function Numbers({ children }: { children: ReactNode }) {
  return (
    <details className="numbers">
      <summary>Pokaż liczby w tabeli</summary>
      {children}
    </details>
  );
}
