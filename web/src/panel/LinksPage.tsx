import { type FormEvent, type MouseEvent, useCallback, useEffect, useRef, useState } from "react";
import { accessLink, isOnlyHere, LIST_ADDRESS } from "./address.ts";
import { type AccessLink, createLink, disableLink, listLinks, type NewLink } from "./api.ts";
import { LINK_TEXT, shortTermText } from "./format.ts";
import { Back } from "./Icons.tsx";
import { StateBox } from "./StateBox.tsx";

const REFRESH_MS = 10_000;

export function LinksPage({ onExpired }: { onExpired: () => void }) {
  const [links, setLinks] = useState<AccessLink[] | null>(null);
  const [failed, setFailed] = useState(false);
  // Kod jest tylko tutaj i znika po wyjściu z zakładki.
  const [created, setCreated] = useState<NewLink | null>(null);
  const page = useRef<HTMLElement>(null);
  const present = useRef(true);
  const changes = useRef(0);

  const load = useCallback(() => {
    const before = changes.current;
    void listLinks().then((answer) => {
      if (!present.current) return;
      if ("problem" in answer && answer.problem === "no-session") return onExpired();
      setFailed("problem" in answer);
      // Lista pobrana przed zmianą pokazałaby stary stan.
      if ("data" in answer && before === changes.current) setLinks(answer.data);
    });
  }, [onExpired]);

  useEffect(() => {
    present.current = true;
    page.current?.focus();
    load();
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, REFRESH_MS);
    return () => {
      present.current = false;
      clearInterval(timer);
    };
  }, [load]);

  const change = (link: NewLink | null) => {
    changes.current += 1;
    if (link) setCreated(link);
    load();
  };

  return (
    <article ref={page} className="page links" tabIndex={0} aria-label="Linki dla klientów">
      <a className="page__back" href={LIST_ADDRESS}>
        <Back />
        Rozmowy
      </a>
      <header className="page__head">
        <h1>Linki dla klientów</h1>
        <p>Jeden link wystarcza na 5 rozmów i działa 14 dni.</p>
      </header>
      <p className="links__notice">Na razie rozmowę można zacząć także bez linku.</p>
      <CreateForm onCreated={change} onFailed={() => change(null)} onExpired={onExpired} />
      {created && <Created key={created.id} link={created} />}
      <section className="links__list" aria-labelledby="links-title">
        <h2 id="links-title">Utworzone linki</h2>
        {!links && !failed && <StateBox title="Wczytuję linki" />}
        {!links && failed && (
          <StateBox
            title="Nie mogę teraz pokazać linków"
            text="Utworzone linki są zapisane. Spróbuj ponownie za chwilę."
            onRetry={load}
          />
        )}
        <div className="list__alerts" role="status">
          {links && failed && <p>Nie mogę odświeżyć linków. Próbuję co kilka sekund.</p>}
        </div>
        {links?.length === 0 && (
          <StateBox title="Nie ma jeszcze linków" text="Wpisz podpis i utwórz pierwszy link." />
        )}
        {links && links.length > 0 && (
          <ul>
            {links.map((link) => (
              <Row
                key={link.id}
                link={link}
                onDisabled={() => {
                  setLinks((all) =>
                    (all ?? []).map((one) => (one.id === link.id ? { ...one, state: "disabled" } : one)),
                  );
                  setCreated((shown) => (shown?.id === link.id ? null : shown));
                  change(null);
                }}
                onExpired={onExpired}
              />
            ))}
          </ul>
        )}
      </section>
    </article>
  );
}

interface FormProps {
  onCreated: (link: NewLink) => void;
  onFailed: () => void;
  onExpired: () => void;
}

function CreateForm({ onCreated, onFailed, onExpired }: FormProps) {
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  async function send(event: FormEvent) {
    event.preventDefault();
    const field = input.current;
    if (!field || waiting) return;
    if (!field.value.trim()) {
      setError("Wpisz podpis.");
      return field.focus();
    }
    setWaiting(true);
    setError("");
    const answer = await createLink(field.value);
    setWaiting(false);
    if ("data" in answer) {
      field.value = "";
      return onCreated(answer.data);
    }
    if (answer.problem === "no-session") return onExpired();
    setError("Nie udało się utworzyć linku. Spróbuj ponownie.");
    field.focus();
    // Odpowiedź mogła zginąć po drodze. Lista pokaże, czy link jednak powstał.
    onFailed();
  }

  return (
    <form className="links__card" noValidate onSubmit={send}>
      <label htmlFor="label">Podpis linku</label>
      <div className="links__row">
        <input
          ref={input}
          id="label"
          name="label"
          maxLength={60}
          autoComplete="off"
          aria-invalid={error !== ""}
          aria-describedby="label-error label-hint"
        />
        <button type="submit" className="button" aria-disabled={waiting}>
          {waiting ? "Tworzę" : "Utwórz link"}
        </button>
      </div>
      <p id="label-hint">Dla kogo jest link. Podpis widać tylko w panelu.</p>
      <p id="label-error" className="links__error" role="alert">
        {error}
      </p>
    </form>
  );
}

function Created({ link }: { link: NewLink }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const { origin, hostname } = window.location;

  useEffect(() => button.current?.focus(), []);

  async function copy() {
    setCopied(null);
    try {
      // Przeglądarka daje schowek tylko stronie z https albo z tego komputera.
      await navigator.clipboard.writeText(accessLink(origin, link.code));
      setCopied(true);
    } catch {
      setCopied(false);
      input.current?.focus();
      input.current?.select();
    }
  }

  return (
    <section className="links__card links__card--new" aria-labelledby="created-title">
      <h2 id="created-title">Link gotowy: {link.label}</h2>
      <div className="links__row">
        <input
          ref={input}
          readOnly
          aria-label="Link do wysłania"
          value={accessLink(origin, link.code)}
          onFocus={(event) => event.currentTarget.select()}
        />
        <button ref={button} type="button" className="button" onClick={copy}>
          Kopiuj
        </button>
      </div>
      <p>Zapisz go teraz. Później nie da się go ponownie pokazać.</p>
      {isOnlyHere(hostname) && (
        <p>Ten link zadziała tylko na tym komputerze, bo panel jest otwarty pod adresem {hostname}.</p>
      )}
      <p role="status">
        {copied === true && "Skopiowano."}
        {copied === false && "Przeglądarka nie pozwala kopiować. Link jest zaznaczony, więc skopiuj go ręcznie."}
      </p>
    </section>
  );
}

/** Drugi klik szybkiego podwójnego kliknięcia trafia w przycisk, który dopiero się pojawił. */
const isDoubleClick = (event: MouseEvent) => event.detail > 1;

interface RowProps {
  link: AccessLink;
  onDisabled: () => void;
  onExpired: () => void;
}

function Row({ link, onDisabled, onExpired }: RowProps) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");
  const saving = useRef(false);
  const row = useRef<HTMLLIElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const { label, state } = link;

  function cancel() {
    setAsking(false);
    button.current?.focus();
  }

  async function disable() {
    if (saving.current) return;
    saving.current = true;
    setError("");
    const answer = await disableLink(link.id);
    saving.current = false;
    if ("problem" in answer && answer.problem === "no-session") return onExpired();
    if ("problem" in answer && answer.problem !== "missing") {
      return setError("Nie udało się wyłączyć linku. Spróbuj ponownie.");
    }
    setAsking(false);
    // Przyciski zaraz znikną, więc zaznaczenie przechodzi na cały wiersz.
    row.current?.focus();
    onDisabled();
  }

  return (
    <li ref={row} className="link" tabIndex={-1}>
      <div className="link__text">
        <strong>{label}</strong>
        <span className="tag" data-state={state}>
          {LINK_TEXT[state]}
        </span>
        <span>
          Pozostałe rozmowy: {link.remaining}. Ważny do: {shortTermText(link.expires_at)}
        </span>
      </div>
      {(state === "active" || state === "used_up") && (
        <div className="link__actions">
          <button
            ref={button}
            type="button"
            className={asking ? "button" : "quiet-button"}
            aria-label={`${asking ? "Potwierdź wyłączenie" : "Wyłącz"}: ${label}`}
            onClick={(event) => {
              if (isDoubleClick(event)) return;
              if (asking) void disable();
              else setAsking(true);
            }}
          >
            {asking ? "Potwierdź wyłączenie" : "Wyłącz"}
          </button>
          {asking && (
            <button type="button" className="quiet-button" aria-label={`Anuluj: ${label}`} onClick={(event) => !isDoubleClick(event) && cancel()}>
              Anuluj
            </button>
          )}
        </div>
      )}
      <p className="link__error" role="alert">
        {error}
      </p>
    </li>
  );
}
