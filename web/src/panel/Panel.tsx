import { useCallback, useState } from "react";
import { Login } from "./Login.tsx";
import { Workspace } from "./Workspace.tsx";
import "../styles/tokens.css";
import "../styles/base.css";
import "../styles/panel.css";

type Entry = "in" | "out" | "expired";

/** Rozmowy są tylko w pamięci `Workspace`, więc powrót do logowania od razu je usuwa. */
export function Panel() {
  // Czy sesja trwa, wie tylko serwer. Pierwsze pytanie o listę to sprawdza.
  const [entry, setEntry] = useState<Entry>("in");
  const leave = useCallback((expired: boolean) => setEntry(expired ? "expired" : "out"), []);

  if (entry === "in") return <Workspace onLeave={leave} />;
  return <Login expired={entry === "expired"} onEnter={() => setEntry("in")} />;
}
