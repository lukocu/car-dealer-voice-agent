import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { LIST_ADDRESS } from "./address.ts";
import {
  type Answer,
  type BookedDrive,
  type ContactRequest,
  type Conversation,
  type Message,
  readConversation,
} from "./api.ts";
import { Chance } from "./Chance.tsx";
import { dayText, DRIVE_TEXT, lengthText, termText, timeText } from "./format.ts";
import { Back, Check, Cross, Handset } from "./Icons.tsx";
import { Phone } from "./Phone.tsx";
import { StateBox } from "./StateBox.tsx";

const REFRESH_MS = 10_000;
const RATING_WAIT_MS = 15 * 60_000;

/** Świeża rozmowa, której serwer jeszcze nie ocenił. */
const waitsForRating = ({ rating, ended_at }: Conversation, now: Date) =>
  rating === null && now.getTime() - Date.parse(ended_at) < RATING_WAIT_MS;

interface PageProps {
  id: number;
  /** Inna, gdy zmieni się prośba lub jazda na liście obok. Rozmowa pokazuje wtedy nowy stan. */
  version: string;
  onExpired: () => void;
}

export function ConversationPage({ id, version, onExpired }: PageProps) {
  const [result, setResult] = useState<{ answer: Answer<Conversation>; readAt: Date } | null>(null);
  const page = useRef<HTMLElement>(null);
  const present = useRef(true);
  const readingAt = useRef<number | null>(null);

  const load = useCallback(() => {
    void readConversation(id).then((answer) => {
      if (!present.current) return;
      if ("problem" in answer && answer.problem === "no-session") onExpired();
      else {
        readingAt.current = transcriptTop(page.current);
        setResult((shown) => {
          // Nieudane odświeżenie nie zabiera tekstu, który ktoś właśnie czyta.
          const keep = shown && "data" in shown.answer && "problem" in answer && answer.problem === "failure";
          return { answer: keep ? shown.answer : answer, readAt: new Date() };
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

  useEffect(load, [load, version]);

  const answer = result?.answer;
  const waiting = result !== null && "data" in result.answer && waitsForRating(result.answer.data, result.readAt);
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [waiting, load]);

  // Ocena pojawia się nad zapisem. Czytane zdanie zostaje w tym samym miejscu ekranu.
  useLayoutEffect(() => {
    const before = readingAt.current;
    const after = transcriptTop(page.current);
    readingAt.current = null;
    if (before !== null && after !== null && before < 0) page.current!.scrollTop += after - before;
  }, [result]);

  return (
    <article ref={page} className="page" tabIndex={0} aria-label="Zapis rozmowy">
      <a className="page__back" href={LIST_ADDRESS}>
        <Back />
        Rozmowy
      </a>
      {!(answer && "data" in answer) && <h1 className="sr-only">Zapis rozmowy</h1>}
      {!answer && <StateBox title="Wczytuję rozmowę" />}
      {result && answer && "data" in answer && (
        <Content conversation={answer.data} now={result.readAt} waiting={waiting} />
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

/** Miejsce początku zapisu na ekranie. Ujemne, gdy ktoś przewinął dalej. */
const transcriptTop = (page: HTMLElement | null) =>
  page?.querySelector(".messages")?.getBoundingClientRect().top ?? null;

interface ContentProps {
  conversation: Conversation;
  now: Date;
  waiting: boolean;
}

function Content({ conversation, now, waiting }: ContentProps) {
  const { started_at, ended_at, messages, drives, contacts, is_example, rating } = conversation;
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
      <Chance rating={rating} waiting={waiting} />
      {drives.map((drive, position) => (
        <Drive key={position} drive={drive} isExample={is_example} />
      ))}
      {drives.length === 0 && !rating?.reason && <p className="page__no-drive">Bez umówionej jazdy</p>}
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
    <section className="booked" data-state={drive.state} aria-label={`Jazda próbna: ${drive.car_name}`}>
      <h2>
        {drive.state === "cancelled" ? <Cross /> : <Check />}
        {DRIVE_TEXT[drive.state]}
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
