import { useCallback, useEffect, useRef, useState } from "react";
import { LIST_ADDRESS, useOpenConversation } from "./address.ts";
import { type Answer, type ConversationRow, listConversations, logOut } from "./api.ts";
import { ConversationList } from "./ConversationList.tsx";
import { ConversationPage } from "./ConversationPage.tsx";
import { StateBox } from "./StateBox.tsx";

/** Nowa rozmowa pojawia się sama, a po końcu sesji treść znika z ekranu bez klikania. */
const REFRESH_MS = 10_000;

export function Workspace({ onLeave }: { onLeave: (expired: boolean) => void }) {
  const [list, setList] = useState<{ rows: ConversationRow[]; readAt: Date } | null>(null);
  const [failed, setFailed] = useState(false);
  const [logOutFailed, setLogOutFailed] = useState(false);
  const loaded = useRef(false);
  const present = useRef(true);
  const openId = useOpenConversation();

  const refresh = useCallback(() => {
    const show = (answer: Answer<ConversationRow[]>) => {
      // Odpowiedź, która przyszła po wylogowaniu, nikogo już nie dotyczy.
      if (!present.current) return;
      if ("data" in answer) {
        loaded.current = true;
        setList({ rows: answer.data, readAt: new Date() });
        setFailed(false);
      } else if (answer.problem === "no-session") {
        onLeave(loaded.current);
      } else {
        setFailed(true);
      }
    };
    void listConversations().then(show);
  }, [onLeave]);

  useEffect(() => {
    present.current = true;
    const refreshVisible = () => {
      if (!document.hidden) refresh();
    };
    refresh();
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

  if (!list) {
    return (
      <main className="wait">
        <h1 className="sr-only">Rozmowy z klientami</h1>
        {failed ? (
          <StateBox
            title="Nie mogę teraz pokazać rozmów"
            text="Zapisane rozmowy są bezpieczne. Spróbuj ponownie za chwilę."
            onRetry={refresh}
          />
        ) : (
          <StateBox title="Wczytuję rozmowy" />
        )}
      </main>
    );
  }

  return (
    <main className="workspace" data-open={openId !== null}>
      <ConversationList
        rows={list.rows}
        now={list.readAt}
        openId={openId}
        stale={failed}
        logOutFailed={logOutFailed}
        onLogOut={leave}
      />
      <div className="workspace__page">
        {openId !== null ? (
          <ConversationPage key={openId} id={openId} onExpired={expire} />
        ) : (
          list.rows.length > 0 && (
            <StateBox title="Wybierz rozmowę" text="Pokażę tu cały zapis i umówioną jazdę." />
          )
        )}
      </div>
    </main>
  );
}
