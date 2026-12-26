import { useEffect, useRef } from "react";
import { conversationAddress } from "./address.ts";
import type { ConversationRow } from "./api.ts";
import { dayText, lengthText, shortTermText, timeText } from "./format.ts";
import { Check } from "./Icons.tsx";
import { StateBox } from "./StateBox.tsx";

interface ListProps {
  rows: ConversationRow[];
  now: Date;
  openId: number | null;
  stale: boolean;
  logOutFailed: boolean;
  onLogOut: () => void;
}

/** Kolejne rozmowy z tego samego dnia mają jeden nagłówek. */
function groupByDay(rows: ConversationRow[], now: Date) {
  const groups: { day: string; rows: ConversationRow[] }[] = [];
  for (const row of rows) {
    const day = dayText(row.started_at, now);
    if (groups.at(-1)?.day !== day) groups.push({ day, rows: [] });
    groups.at(-1)!.rows.push(row);
  }
  return groups;
}

export function ConversationList({ rows, now, openId, stale, logOutFailed, onLogOut }: ListProps) {
  const list = useRef<HTMLElement>(null);
  const previousId = useRef(openId);

  // Po powrocie z rozmowy zaznaczenie wraca na jej wiersz.
  useEffect(() => {
    if (openId === null && previousId.current !== null) {
      list.current
        ?.querySelector<HTMLElement>(`[href="${conversationAddress(previousId.current)}"]`)
        ?.focus();
    }
    previousId.current = openId;
  }, [openId]);

  return (
    <section ref={list} className="list" aria-labelledby="list-title">
      <header className="list__head">
        <h1 id="list-title">Rozmowy</h1>
        <button type="button" className="quiet-button" onClick={onLogOut}>
          Wyloguj
        </button>
      </header>
      <div className="list__alerts" role="status">
        {logOutFailed && <p>Nie udało się wylogować. Spróbuj ponownie.</p>}
        {stale && <p>Nie mogę odświeżyć listy. Próbuję co kilka sekund.</p>}
      </div>
      {rows.length === 0 && (
        <StateBox
          title="Nie ma jeszcze rozmów"
          text="Rozmowa pojawi się tu sama, gdy klient ją zakończy. Zapis znika po 7 dniach."
        />
      )}
      {groupByDay(rows, now).map((group) => (
        <section key={group.rows[0]!.id}>
          <h2 className="list__day">{group.day}</h2>
          <ul>
            {group.rows.map((row) => (
              <li key={row.id}>
                <Row row={row} open={row.id === openId} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </section>
  );
}

function Row({ row, open }: { row: ConversationRow; open: boolean }) {
  return (
    <a className="row" href={conversationAddress(row.id)} aria-current={open ? "true" : undefined}>
      <span className="row__time">
        <strong>{timeText(row.started_at)}</strong> {lengthText(row.started_at, row.ended_at)}
        {row.is_example && <span className="tag">Przykład</span>}
      </span>
      <span className="row__words">{row.first_words}</span>
      {row.drives.map((drive) => (
        <span key={drive.car_name + drive.starts_at} className="row__drive">
          <Check />
          <span>
            <span className="sr-only">Umówiona jazda: </span>
            {drive.car_name}, {shortTermText(drive.starts_at)}
          </span>
        </span>
      ))}
      {row.drives.length === 0 && <span className="row__no-drive">Bez umówionej jazdy</span>}
    </a>
  );
}
