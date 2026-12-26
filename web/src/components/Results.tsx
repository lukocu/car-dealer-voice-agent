import { useLayoutEffect, useRef, useState } from "react";
import type { Car } from "../conversation/conversation.ts";
import type { Screen } from "../conversation/screen.ts";
import { CarCard } from "./CarCard.tsx";
import { REDUCED_MOTION } from "./useMediaQuery.ts";
import { VoiceMark } from "./VoiceMark.tsx";

/** Przewija tylko listę kart, nigdy całą stronę. */
function reveal(list: HTMLElement, card: HTMLElement) {
  // offsetTop pomija ruch wjeżdżającej karty, więc lista nie staje za nisko.
  const style = window.getComputedStyle(list);
  list.scrollTo({
    left: card.offsetLeft - list.offsetLeft - Number.parseFloat(style.paddingLeft),
    top: card.offsetTop - list.offsetTop - Number.parseFloat(style.paddingTop),
    behavior: window.matchMedia(REDUCED_MOTION).matches ? "auto" : "smooth",
  });
}

interface CardsProps {
  cars: readonly Car[];
  currentId: number | null;
  /** Auta, którymi można teraz umówić jazdę. */
  bookableIds: readonly number[];
  waiting: boolean;
  onBook: (carId: number) => void;
}

function Cards({ cars, currentId, bookableIds, waiting, onBook }: CardsProps) {
  const list = useRef<HTMLDivElement>(null);
  const [broken, setBroken] = useState<readonly string[]>([]);
  const hasFocus = cars.some(
    ({ id, photo }) => bookableIds.includes(id) || (photo && !broken.includes(photo.url)),
  );
  const ids = cars.map(({ id }) => id).join();

  // Nowy wynik zaczyna się od pierwszej karty, potem lista idzie za agentem.
  useLayoutEffect(() => {
    const card =
      list.current?.querySelector<HTMLElement>("[aria-current]") ?? list.current?.firstElementChild;
    if (list.current && card instanceof HTMLElement) reveal(list.current, card);
  }, [ids, currentId]);

  return (
    <div
      ref={list}
      className="cards"
      // Bez przycisków i linków klawiatura nie miałaby jak przewinąć kart.
      {...(!hasFocus && { tabIndex: 0, role: "group", "aria-label": "Karty" })}
    >
      {cars.map((car) => (
        <CarCard
          key={car.id}
          car={car}
          current={car.id === currentId}
          onBrokenPhoto={(url) => setBroken((urls) => [...urls, url])}
          onBook={bookableIds.includes(car.id) ? onBook : undefined}
          waiting={waiting}
        />
      ))}
    </div>
  );
}

interface ResultsProps extends CardsProps {
  screen: Screen;
  started: boolean;
}

export function Results({ screen, started, ...cards }: ResultsProps) {
  return (
    <section className="results" aria-label="Pasujące auta">
      {cards.cars.length ? (
        <>
          <h2 className="results__title">Pasujące auta</h2>
          <Cards {...cards} />
        </>
      ) : (
        <div className="hero">
          <VoiceMark />
          {started && !screen.notice && (
            <p className="hero__state" aria-hidden="true">
              {screen.label}
            </p>
          )}
          {!screen.notice && <p className="hero__hint">{screen.hint}</p>}
        </div>
      )}
    </section>
  );
}
