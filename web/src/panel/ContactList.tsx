import { useCallback, useEffect, useId, useRef, useState } from "react";
import { conversationAddress } from "./address.ts";
import { type Answer, type ContactRequest, type ContactRow, readContact, setContactHandled } from "./api.ts";
import { dayText, timeText } from "./format.ts";
import { Arrow, Check } from "./Icons.tsx";
import { Phone } from "./Phone.tsx";

interface ContactListProps {
  waiting: ContactRow[];
  /** Załatwione od otwarcia strony. Zostają na liście, żeby pomyłkę dało się cofnąć. */
  done: ContactRow[];
  now: Date;
  onChange: (row: ContactRow, handled: boolean) => void;
  onExpired: () => void;
}

export function ContactList({ waiting, done, now, onChange, onExpired }: ContactListProps) {
  const rows = [...waiting, ...done].sort(
    (one, other) => Date.parse(other.created_at) - Date.parse(one.created_at) || other.id - one.id,
  );
  if (rows.length === 0) return null;
  return (
    <section className="contacts" aria-labelledby="contacts-title">
      <h2 id="contacts-title">
        Do kontaktu
        {waiting.length > 0 && <span className="contacts__count">{waiting.length}</span>}
      </h2>
      <ul>
        {rows.map((row) => (
          <Contact
            key={row.id}
            row={row}
            handled={done.includes(row)}
            now={now}
            onChange={onChange}
            onExpired={onExpired}
          />
        ))}
      </ul>
    </section>
  );
}

interface ContactProps extends Pick<ContactListProps, "now" | "onChange" | "onExpired"> {
  row: ContactRow;
  handled: boolean;
}

function Contact({ row, handled, now, onChange, onExpired }: ContactProps) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const saving = useRef(false);
  const detailsId = useId();
  const action = handled ? "Cofnij" : "Załatwione";

  async function change() {
    if (saving.current) return;
    saving.current = true;
    setError("");
    const answer = await setContactHandled(row.id, !handled);
    saving.current = false;
    if ("data" in answer) onChange(row, !handled);
    else if (answer.problem === "no-session") onExpired();
    else if (answer.problem === "missing") setError("Tej prośby już nie ma. Znika po 7 dniach.");
    else setError("Nie udało się zapisać. Spróbuj ponownie.");
  }

  return (
    <li className="contact" data-handled={handled}>
      <button
        type="button"
        className="contact__open"
        aria-expanded={open}
        aria-controls={open ? detailsId : undefined}
        onClick={() => setOpen(!open)}
      >
        <Arrow />
        <span>
          <strong>{row.client_name}</strong>
          {row.is_example && <span className="tag">Przykład</span>}
          <span className="contact__matter">{row.matter}</span>
          <span className="contact__time">
            {dayText(row.created_at, now)}, {timeText(row.created_at)}
          </span>
        </span>
      </button>
      <div className="contact__state">
        {handled && (
          <span className="contact__done">
            <Check />
            Załatwione
          </span>
        )}
        {/* Ten sam przycisk zmienia napis, więc zaznaczenie z klawiatury na nim zostaje. */}
        <button
          type="button"
          className="quiet-button"
          aria-label={`${action}: ${row.client_name}`}
          onClick={change}
        >
          {action}
        </button>
      </div>
      <p className="contact__error" role="alert">
        {error}
      </p>
      {open && <Details id={detailsId} row={row} onExpired={onExpired} />}
    </li>
  );
}

/** Numer przychodzi dopiero po rozwinięciu prośby. */
function Details({ id, row, onExpired }: { id: string; row: ContactRow; onExpired: () => void }) {
  const [answer, setAnswer] = useState<Answer<ContactRequest> | null>(null);
  const present = useRef(true);

  const load = useCallback(() => {
    void readContact(row.id).then((result) => {
      if (!present.current) return;
      if ("problem" in result && result.problem === "no-session") onExpired();
      else setAnswer(result);
    });
  }, [row.id, onExpired]);

  useEffect(() => {
    present.current = true;
    load();
    return () => {
      present.current = false;
    };
  }, [load]);

  const contact = answer && "data" in answer ? answer.data : null;
  // Rozmowa zapisuje się po zakończeniu, więc odświeżona lista może już znać jej numer.
  const conversationId = row.conversation_id ?? contact?.conversation_id;
  return (
    <div id={id} className="contact__details" role="status">
      {!answer && <p>Wczytuję numer</p>}
      {answer && "problem" in answer && (
        <>
          <p>
            {answer.problem === "missing"
              ? "Tej prośby już nie ma. Znika po 7 dniach."
              : "Nie mogę teraz pokazać numeru."}
          </p>
          {answer.problem !== "missing" && (
            <button type="button" className="quiet-button" onClick={load}>
              Spróbuj ponownie
            </button>
          )}
        </>
      )}
      {contact && (
        <>
          <p className="contact__phone">
            <Phone number={contact.phone} isExample={contact.is_example} />
          </p>
          {conversationId ? (
            <a href={conversationAddress(conversationId)}>Otwórz rozmowę</a>
          ) : (
            <p>Rozmowa jeszcze trwa albo nie została zapisana</p>
          )}
        </>
      )}
    </div>
  );
}
