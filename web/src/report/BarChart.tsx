export interface Bar {
  label: string;
  note?: string;
  value: number;
  text: string;
  /** Drugi wynik, pokazany kropką. */
  dot?: number;
}

interface Props {
  title: string;
  bars: readonly Bar[];
  top: number;
  limit: number;
  limitText: string;
}

const HEIGHT = 20;

/**
 * Słupki z linią progu. Podpisy są zwykłym tekstem obok, więc nie maleją na telefonie.
 * Sam rysunek pomija czytnik ekranu, bo te same liczby są w podpisach i w tabeli.
 */
export function BarChart({ title, bars, top, limit, limitText }: Props) {
  const along = (value: number) => `${(100 * value) / top}%`;
  const dots = bars.some((bar) => bar.dot !== undefined);

  return (
    <figure className="chart">
      <figcaption className="chart__title">{title}</figcaption>
      <ul className="chart__legend" aria-hidden="true">
        {dots && (
          <>
            <li>
              <span className="chart__key chart__key--bar" /> oficjalny wynik
            </li>
            <li>
              <span className="chart__key chart__key--dot" /> po poprawce kontroli
            </li>
          </>
        )}
        <li>
          <span className="chart__key chart__key--limit" /> {limitText}
        </li>
      </ul>
      <ul className="chart__rows">
        {bars.map((bar) => (
          <li className="chart__row" key={bar.label}>
            <span className="chart__label">
              {bar.label}
              {bar.note && <small>{bar.note}</small>}
            </span>
            <svg className="chart__plot" height={HEIGHT + 12} aria-hidden="true">
              <rect className="chart__bar" x="0" y="6" width={along(bar.value)} height={HEIGHT} rx="4" />
              <rect className="chart__bar" x="0" y="6" width="4" height={HEIGHT} />
              <line className="chart__limit" x1={along(limit)} x2={along(limit)} y1="0" y2={HEIGHT + 12} />
              {bar.dot !== undefined && (
                <circle className="chart__dot" cx={along(bar.dot)} cy={HEIGHT / 2 + 6} r="6" />
              )}
            </svg>
            <strong className="chart__value">{bar.text}</strong>
          </li>
        ))}
      </ul>
    </figure>
  );
}
