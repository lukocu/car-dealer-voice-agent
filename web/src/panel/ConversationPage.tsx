import { useCallback, useEffect, useRef, useState } from "react";
import { LIST_ADDRESS } from "./address.ts";
import {
  type Answer,
  type BookedDrive,
  type ContactRequest,
  type Conversation,
  type Message,
  readConversation,
} from "./api.ts";
import { dayText, lengthText, termText, timeText } from "./format.ts";
import { Back, Check, Handset } from "./Icons.tsx";
import { Phone } from "./Phone.tsx";
import { StateBox } from "./StateBox.tsx";

interface PageProps {
  id: number;
  /** Rośnie, gdy pracownik zmieni prośbę na liście obok. Rozmowa pokazuje wtedy nowy stan. */
  changes: number;
  onExpired: () => void;
}

export function ConversationPage({ id, changes, onExpired }: PageProps) {
  const [result, setResult] = useState<{ answer: Answer<Conversation>; readAt: Date } | null>(null);
  const page = useRef<HTMLElement>(null);
  const present = useRef(true);

  const load = useCallback(() => {
    void readConversation(id).then((answer) => {
      if (!present.current) return;
      if ("problem" in answer && answer.problem === "no-session") onExpired();
      else {
        setResult((shown) => {
          // Nieudane odświeżenie nie zabiera tekstu, który ktoś właśnie czyta.
          const keep = shown && "data" in shown.answer && "problem" in answer && answer.problem === "failure";
          return keep ? shown : { answer, readAt: new Date() };
        });
      }
    });
  }, [id, onExpired]);

  const retry = () => {
    setResult(null);
    load();
  };

  useEffect(() => {
    present.current = true;
    // Lista na telefonie właśnie znikła, więc zaznaczenie przechodzi na rozmowę.
    page.current?.focus();
    return () => {
      present.current = false;
    };
  }, []);

  useEffect(load, [load, changes]);

  const answer = result?.answer;
  return (
    <article ref={page} className="page" tabIndex={0} aria-label="Zapis rozmowy">
      <a className="page__back" href={LIST_ADDRESS}>
        <Back />
        Rozmowy
      </a>
      {!(answer && "data" in answer) && <h1 className="sr-only">Zapis rozmowy</h1>}
      {!answer && <StateBox title="Wczytuję rozmowę" />}
      {result && answer && "data" in answer && (
        <Content conversation={answer.data} now={result.readAt} />
      )}
      {answer && "problem" in answer && answer.problem === "missing" && (
        <StateBox title="Nie ma tej rozmowy" text="Zapis znika po 7 dniach od rozmowy." />
      )}
      {answer && "problem" in answer && answer.problem !== "missing" && (
        <StateBox
          title="Nie mogę teraz pokazać tej rozmowy"
          text="Spróbuj ponownie za chwilę."
          onRetry={retry}
        />
      )}
    </article>
  );
}

function Content({ conversation, now }: { conversation: Conversation; now: Date }) {
  const { started_at, ended_at, messages, drives, contacts, is_example } = conversation;
  return (
    <>
      <header className="page__head">
        <h1>
          {dayText(started_at, now)}, {timeText(started_at)}
        </h1>
        <p>
          Rozmowa trwała {lengthText(started_at, ended_at)}
          {is_example && <span className="tag">Przykład</span>}
        </p>
        {is_example && <p>Ta rozmowa jest zmyślona, razem z imieniem i numerem.</p>}
      </header>
      {drives.map((drive) => (
        <Drive key={drive.car_name + drive.starts_at} drive={drive} isExample={is_example} />
      ))}
      {drives.length === 0 && <p className="page__no-drive">Bez umówionej jazdy</p>}
      {contacts.map((contact) => (
        <Contact key={contact.id} contact={contact} />
      ))}
      <h2 className="sr-only">Wypowiedzi</h2>
      <ol className="messages">
        {messages.map((message, position) => (
          <Line key={position} message={message} />
        ))}
      </ol>
    </>
  );
}

function Drive({ drive, isExample }: { drive: BookedDrive; isExample: boolean }) {
  return (
    <section className="booked" aria-label={`Jazda próbna: ${drive.car_name}`}>
      <h2>
        <Check />
        Jazda umówiona
      </h2>
      <dl>
        <div>
          <dt>Auto</dt>
          <dd>{drive.car_name}</dd>
        </div>
        <div>
          <dt>Termin</dt>
          <dd>{termText(drive.starts_at)}</dd>
        </div>
        <div>
          <dt>Imię</dt>
          <dd>{drive.client_name}</dd>
        </div>
        <div>
          <dt>Telefon</dt>
          <dd>
            <Phone number={drive.phone} isExample={isExample} />
          </dd>
        </div>
      </dl>
    </section>
  );
}

function Contact({ contact }: { contact: ContactRequest }) {
  return (
    <section className="booked" aria-label={`Prośba o kontakt: ${contact.matter}`}>
      <h2>
        <Handset />
        Prośba o kontakt
      </h2>
      <dl>
        <div>
          <dt>Sprawa</dt>
          <dd>{contact.matter}</dd>
        </div>
        <div>
          <dt>Stan</dt>
          <dd>{contact.handled_at ? "Załatwiona" : "Czeka"}</dd>
        </div>
        <div>
          <dt>Imię</dt>
          <dd>{contact.client_name}</dd>
        </div>
        <div>
          <dt>Telefon</dt>
          <dd>
            <Phone number={contact.phone} isExample={contact.is_example} />
          </dd>
        </div>
      </dl>
    </section>
  );
}

function Line({ message }: { message: Message }) {
  return (
    <li className={`message message--${message.role}`}>
      <span className="message__who">
        <strong>{message.role === "client" ? "Klient" : "Asystent AI"}</strong> {timeText(message.at)}
      </span>
      <p>{message.text}</p>
      {message.interrupted && <span className="message__cut">przerwane</span>}
    </li>
  );
}
