import { useSyncExternalStore } from "react";
import type { Car, Conversation, ConversationState } from "./conversation/conversation.ts";

const LABELS: Record<ConversationState, string> = {
  start: "Opowiedz, jakiego auta szukasz",
  connecting: "Łączę",
  listening: "Słucham",
  muted: "Mikrofon wyłączony",
  thinking: "Sprawdzam auta",
  speaking: "Mówię",
  denied: "Brak zgody na mikrofon",
  error: "Połączenie przerwane",
  ended: "Rozmowa zakończona",
};
const START_BUTTONS: Partial<Record<ConversationState, string>> = {
  start: "Zacznij rozmowę",
  denied: "Spróbuj ponownie",
  error: "Połącz ponownie",
  ended: "Zacznij nową rozmowę",
};

const number = new Intl.NumberFormat("pl-PL", { useGrouping: "always" });

function CarData({ car }: { car: Car }) {
  const name = `${car.brand} ${car.model}`;
  return (
    <li>
      <h3>{name}</h3>
      {car.photo && (
        <figure>
          <img src={car.photo.url} alt={`${name}, zdjęcie poglądowe`} width={320} height={200} />
          <figcaption>
            zdjęcie poglądowe, fot. <a href={car.photo.source_url}>{car.photo.author}</a>,{" "}
            <a href={car.photo.license_url}>{car.photo.license}</a>, zmienione
          </figcaption>
        </figure>
      )}
      <p>
        {car.year} · {number.format(car.mileage_km)} km · {car.colour}
      </p>
      <p>
        {car.fuel} · {car.power_hp} KM · {car.transmission}
      </p>
      <p>{number.format(car.price_pln)} zł</p>
    </li>
  );
}

/** Celowo prosty ekran. Zatwierdzony wygląd dojdzie w następnej części. */
export function App({ conversation }: { conversation: Conversation }) {
  const { state, muted, captions, cars } = useSyncExternalStore(
    conversation.subscribe,
    conversation.getView,
  );
  const startButton = START_BUTTONS[state];

  return (
    <main>
      <p>Rozmawiasz z asystentem AI</p>
      <h1>{LABELS[state]}</h1>
      {startButton ? (
        <button type="button" onClick={conversation.start}>
          {startButton}
        </button>
      ) : (
        <>
          {state !== "connecting" && (
            <button type="button" onClick={conversation.toggleMute}>
              {muted ? "Włącz mikrofon" : "Wyłącz mikrofon"}
            </button>
          )}
          <button type="button" onClick={conversation.end}>
            Zakończ rozmowę
          </button>
        </>
      )}
      <h2>Rozmowa</h2>
      <ol>
        {captions.map(({ id, speaker, text }) => (
          <li key={id}>
            <strong>{speaker === "agent" ? "Asystent" : "Ty"}:</strong> {text}
          </li>
        ))}
      </ol>
      <h2>Auta</h2>
      <ul>
        {cars.map((car) => (
          <CarData key={car.id} car={car} />
        ))}
      </ul>
    </main>
  );
}
