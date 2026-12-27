import { useCallback, useEffect, useRef, useState } from "react";
import { LIST_ADDRESS, usePlace } from "./address.ts";
import {
  type CalendarStatus,
  type ContactRow,
  type ConversationRow,
  listContacts,
  listConversations,
  logOut,
  readCalendar,
} from "./api.ts";
import { CalendarNotice } from "./CalendarNotice.tsx";
import { ContactList } from "./ContactList.tsx";
import { ConversationList } from "./ConversationList.tsx";
import { ConversationPage } from "./ConversationPage.tsx";
import { LinksPage } from "./LinksPage.tsx";
import { StateBox } from "./StateBox.tsx";

/** Nowa rozmowa pojawia się sama, a po końcu sesji treść znika z ekranu bez klikania. */
const REFRESH_MS = 10_000;

/** Każda część ma osobną awarię, więc jedna nie chowa drugiej. */
interface Shown {
  rows: ConversationRow[] | null;
  waiting: ContactRow[] | null;
  calendar: CalendarStatus | null;
  rowsFailed: boolean;
  contactsFailed: boolean;
  calendarFailed: boolean;
  readAt: Date;
}

export function Workspace({ onLeave }: { onLeave: (expired: boolean) => void }) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [done, setDone] = useState<ContactRow[]>([]);
  const [changes, setChanges] = useState(0);
  const [logOutFailed, setLogOutFailed] = useState(false);
  const changeCount = useRef(0);
  const loaded = useRef(false);
  const present = useRef(true);
  const place = usePlace();

  const refresh = useCallback(async () => {
    const before = changeCount.current;
    const [rows, contacts, calendar] = await Promise.all([
      listConversations(),
      listContacts(),
      readCalendar(),
    ]);
    // Odpowiedź, która przyszła po wylogowaniu, nikogo już nie dotyczy.
    if (!present.current) return;
    const answers = [rows, contacts, calendar];
    if (answers.some((answer) => "problem" in answer && answer.problem === "no-session")) {
      return onLeave(loaded.current);
    }
    if ("data" in rows || "data" in contacts) loaded.current = true;
    // Lista pobrana przed kliknięciem „Załatwione” albo „Cofnij” pokazałaby stary stan.
    const fresh = "data" in contacts && before === changeCount.current ? contacts.data : null;
    if (fresh) setDone((all) => all.filter((row) => !fresh.some(({ id }) => id === row.id)));
    setShown((old) => ({
      rows: "data" in rows ? rows.data : (old?.rows ?? null),
      waiting: fresh ?? old?.waiting ?? null,
      calendar: "data" in calendar ? calendar.data : (old?.calendar ?? null),
      rowsFailed: "problem" in rows,
      contactsFailed: "problem" in contacts,
      calendarFailed: "problem" in calendar,
      readAt: new Date(),
    }));
  }, [onLeave]);

  useEffect(() => {
    present.current = true;
    const refreshVisible = () => {
      if (!document.hidden) void refresh();
    };
    void refresh();
    const timer = setInterval(refreshVisible, REFRESH_MS);
    document.addEventListener("visibilitychange", refreshVisible);
    // Przeglądarka może przywrócić całą stronę z pamięci po przycisku „wstecz”.
    window.addEventListener("pageshow", refreshVisible);
    return () => {
      present.current = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisible);
      window.removeEventListener("pageshow", refreshVisible);
    };
  }, [refresh]);

  const expire = useCallback(() => onLeave(true), [onLeave]);

  async function leave() {
    setLogOutFailed(false);
    const answer = await logOut();
    if ("problem" in answer && answer.problem !== "no-session") return setLogOutFailed(true);
    // Następna osoba zaczyna od listy, a nie od cudzej rozmowy.
    window.location.replace(LIST_ADDRESS);
    onLeave(false);
  }

  function changeContact(row: ContactRow, handled: boolean) {
    changeCount.current += 1;
    setChanges(changeCount.current);
    const without = (rows: ContactRow[]) => rows.filter(({ id }) => id !== row.id);
    setDone((rows) => (handled ? [...without(rows), row] : without(rows)));
    setShown((old) => {
      if (!old) return old;
      const others = without(old.waiting ?? []);
      return { ...old, waiting: handled ? others : [...others, row] };
    });
  }

  if (!shown) {
    return (
      <main className="wait">
        <h1 className="sr-only">Rozmowy z klientami</h1>
        <StateBox title="Wczytuję rozmowy" />
      </main>
    );
  }

  // Zmiana jazdy w kalendarzu albo prośby na liście odświeża też otwartą rozmowę.
  const openDrives = shown.rows?.find(({ id }) => id === place)?.drives;
  const version = `${changes} ${JSON.stringify(openDrives)}`;

  return (
    <main className="workspace" data-open={place !== null}>
      <ConversationList
        rows={shown.rows}
        now={shown.readAt}
        place={place}
        stale={shown.rowsFailed}
        contactsStale={shown.contactsFailed}
        calendarStale={shown.calendarFailed}
        logOutFailed={logOutFailed}
        onLogOut={leave}
        onRetry={refresh}
      >
        <CalendarNotice status={shown.calendar} />
        <ContactList
          waiting={shown.waiting ?? []}
          done={done}
          now={shown.readAt}
          onChange={changeContact}
          onExpired={expire}
        />
      </ConversationList>
      <div className="workspace__page">
        {place === "links" && <LinksPage onExpired={expire} />}
        {typeof place === "number" && (
          <ConversationPage key={place} id={place} version={version} onExpired={expire} />
        )}
        {place === null &&
          shown.rows &&
          shown.rows.length > 0 && (
            <StateBox title="Wybierz rozmowę" text="Pokażę tu cały zapis i umówioną jazdę." />
          )}
      </div>
    </main>
  );
}
