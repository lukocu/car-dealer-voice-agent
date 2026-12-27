import type { Level, Rating } from "./api.ts";
import { LEVEL_TEXT, REASON_TEXT } from "./format.ts";

export function LevelTag({ level }: { level: Level }) {
  return <span className={`level level--${level}`}>{LEVEL_TEXT[level]}</span>;
}

interface ChanceProps {
  rating: Rating | null;
  /** Ocena powstaje chwilę po rozmowie. Po tym czasie przestajemy ją obiecywać. */
  waiting: boolean;
}

/** Ocena z wyjaśnieniem w otwartej rozmowie. */
export function Chance({ rating, waiting }: ChanceProps) {
  return (
    <section className="chance" aria-labelledby="chance-title">
      <div className="chance__head">
        <h2 id="chance-title">Szansa na sprzedaż</h2>
        {rating && <LevelTag level={rating.level} />}
      </div>
      {!rating && <p>{waiting ? "Ocena w przygotowaniu" : "Tej rozmowy nie udało się jeszcze ocenić"}</p>}
      {rating && <p>{rating.basis ?? "Rozmowa była za krótka, żeby ocenić szansę."}</p>}
      {rating?.reason && (
        <>
          <h3>Powód braku jazdy</h3>
          <p>
            <strong>{REASON_TEXT[rating.reason]}</strong>
          </p>
          {rating.reason_detail && <p>{rating.reason_detail}</p>}
        </>
      )}
      {rating?.by_ai && <p className="chance__source">Ocena AI na podstawie rozmowy</p>}
    </section>
  );
}
