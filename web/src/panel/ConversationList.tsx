import { type ReactNode, useEffect, useRef } from "react";
import { TRIAL_ADDRESS } from "../conversation/trial.ts";
import { conversationAddress, LINKS_ADDRESS, type Place, placeAddress } from "./address.ts";
import type { ConversationRow } from "./api.ts";
import { LevelTag } from "./Chance.tsx";
import { dayText, DRIVE_TEXT, lengthText, REASON_TEXT, shortTermText, timeText } from "./format.ts";
import { Check, Cross, Handset } from "./Icons.tsx";
import { StateBox } from "./StateBox.tsx";

interface ListProps {
  /** `null`, gdy rozmów nie udało się jeszcze pobrać. */
  rows: ConversationRow[] | null;
  now: Date;
  place: Place;
  stale: boolean;
  contactsStale: boolean;
  calendarStale: boolean;
  logOutFailed: boolean;
  onLogOut: () => void;
  onRetry: () => void;
  /** Problemy z kalendarzem i prośby o kontakt nad rozmowami. */
  children: ReactNode;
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

export function ConversationList(props: ListProps) {
  const { rows, now, place, stale, contactsStale, calendarStale } = props;
  const { logOutFailed, onLogOut, onRetry, children } = props;
  const list = useRef<HTMLElement>(null);
  const previous = useRef(place);
  const clicked = useRef<HTMLElement | null>(null);

  // Po powrocie zaznaczenie wraca na link, który otworzył rozmowę lub zakładkę, albo na wiersz rozmowy.
  useEffect(() => {
    if (place === null && previous.current !== null) {
      const address = placeAddress(previous.current);
      const link = clicked.current;
      const back =
        link?.isConnected && link.getAttribute("href") === address
          ? link
          : list.current?.querySelector<HTMLElement>(`.row[href="${address}"], .list__head [href="${address}"]`);
      back?.focus();
    }
    previous.current = place;
  }, [place]);

  return (
    <section
      ref={list}
      className="list"
      aria-labelledby="list-title"
      onClick={(event) => {
        clicked.current = (event.target as Element).closest("a") ?? clicked.current;
      }}
    >
      <header className="list__head">
        <h1 id="list-title">Rozmowy</h1>
        <a className="quiet-button" href={LINKS_ADDRESS} aria-current={place === "links" ? "page" : undefined}>
          Linki
        </a>
        <button type="button" className="quiet-button" onClick={onLogOut}>
          Wyloguj
        </button>
        <a className="quiet-button list__trial" href={TRIAL_ADDRESS}>
          Rozmowa próbna
        </a>
      </header>
      <div className="list__alerts" role="status">
        {logOutFailed && <p>Nie udało się wylogować. Spróbuj ponownie.</p>}
        {stale && rows && <p>Nie mogę odświeżyć listy. Próbuję co kilka sekund.</p>}
        {contactsStale && <p>Nie mogę odświeżyć próśb o kontakt. Próbuję co kilka sekund.</p>}
        {calendarStale && <p>Nie mogę sprawdzić stanu kalendarza. Próbuję co kilka sekund.</p>}
      </div>
      {children}
      {!rows && (
        <StateBox
          title="Nie mogę teraz pokazać rozmów"
          text="Zapisane rozmowy są bezpieczne. Spróbuj ponownie za chwilę."
          onRetry={onRetry}
        />
      )}
      {rows?.length === 0 && (
        <StateBox
          title="Nie ma jeszcze rozmów"
          text="Rozmowa pojawi się tu sama, gdy klient ją zakończy. Zapis znika po 7 dniach."
        />
      )}
      {groupByDay(rows ?? [], now).map((group) => (
        <section key={group.rows[0]!.id}>
          <h2 className="list__day">{group.day}</h2>
          <ul>
            {group.rows.map((row) => (
              <li key={row.id}>
                <Row row={row} open={row.id === place} />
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
        {row.rating && (
          <>
            <span className="sr-only">Szansa na sprzedaż: </span>
            <LevelTag level={row.rating.level} />
          </>
        )}
        {row.is_example && <span className="tag">Przykład</span>}
      </span>
      <span className="row__words">{row.first_words}</span>
      {row.drives.map((drive, position) => (
        <span key={position} className="row__drive" data-state={drive.state}>
          {drive.state === "cancelled" ? <Cross /> : <Check />}
          <span>
            {/* Ptaszek i termin wystarczą przy zwykłej jeździe. Zmiana ma widoczny napis. */}
            <span className={drive.state === "booked" ? "sr-only" : undefined}>
              {DRIVE_TEXT[drive.state]}:{" "}
            </span>
            {drive.car_name}, {shortTermText(drive.starts_at)}
          </span>
        </span>
      ))}
      {row.has_contact && (
        <span className="row__drive">
          <Handset />
          Prośba o kontakt
        </span>
      )}
      {row.drives.length === 0 && (
        <span className="row__no-drive">
          {row.rating?.reason ? (
            <>
              <span className="sr-only">Powód braku jazdy: </span>
              {REASON_TEXT[row.rating.reason]}
            </>
          ) : (
            "Bez umówionej jazdy"
          )}
        </span>
      )}
    </a>
  );
}
