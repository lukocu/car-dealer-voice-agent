import { useLayoutEffect, useRef, useState } from "react";
import type { Car } from "../conversation/conversation.ts";
import type { Screen } from "../conversation/screen.ts";
import { CarCard } from "./CarCard.tsx";
import { OtherCars } from "./OtherCars.tsx";
import { REDUCED_MOTION } from "./useMediaQuery.ts";
import { VoiceMark } from "./VoiceMark.tsx";

// Położenie bywa zaokrąglone o ułamek piksela.
const SCROLL_MARGIN_PX = 8;

/** Przewija tylko karty i ekran wyników, nigdy całą stronę. */
function reveal(list: HTMLElement, card: HTMLElement, always: boolean) {
  const screen = list.closest<HTMLElement>(".results");
  const { firstElementChild: first, lastElementChild: last } = list;
  if (!screen || !(first instanceof HTMLElement) || !(last instanceof HTMLElement)) return;
  const behavior = window.matchMedia(REDUCED_MOTION).matches ? "auto" : "smooth";
  // offsetLeft i offsetTop pomijają ruch wjeżdżającej karty, więc ekran nie staje za nisko.
  const { paddingLeft } = window.getComputedStyle(list);
  list.scrollTo({ left: card.offsetLeft - list.offsetLeft - Number.parseFloat(paddingLeft), behavior });
  // Niżej niż do ostatniego rzędu kart przewija tylko klient, gdy ogląda listę innych aut.
  const browsing = screen.scrollTop > last.offsetTop - first.offsetTop + SCROLL_MARGIN_PX;
  if (always || !browsing) screen.scrollTo({ top: card.offsetTop - first.offsetTop, behavior });
}

const getIds = (cars: readonly Car[]) => cars.map(({ id }) => id);

/** To, co było na ekranie przed zmianą. */
interface Shown {
  cars: readonly number[];
  others: readonly number[];
  currentId: number | null;
}

interface CardsProps {
  cars: readonly Car[];
  /** Lista pod kartami. */
  others: readonly Car[];
  currentId: number | null;
  /** Auta, którymi można teraz umówić jazdę. */
  bookableIds: readonly number[];
  waiting: boolean;
  onBook: (carId: number) => void;
}

function Cards({ cars, others, currentId, bookableIds, waiting, onBook }: CardsProps) {
  const list = useRef<HTMLDivElement>(null);
  const [broken, setBroken] = useState<readonly string[]>([]);
  const hasFocus = cars.some(
    ({ id, photo }) => bookableIds.includes(id) || (photo && !broken.includes(photo.url)),
  );
  const shown = useRef<Shown>({ cars: [], others: [], currentId: null });

  // Nowy wynik zaczyna się od pierwszej karty, potem ekran idzie za agentem.
  useLayoutEffect(() => {
    const before = shown.current;
    const ids = getIds(cars);
    shown.current = { cars: ids, others: getIds(others), currentId };
    const talking = currentId !== null && currentId !== before.currentId;
    if (!list.current || (!talking && before.cars.join() === ids.join())) return;
    // Auto z listy dostało kartę.
    const added = ids.findIndex((id) => before.others.includes(id));
    const replaced = before.cars.some((id) => !ids.includes(id));
    const card =
      list.current.querySelector("[aria-current]") ?? list.current.children[Math.max(added, 0)];
    if (card instanceof HTMLElement) reveal(list.current, card, replaced || added >= 0);
  }, [cars, others, currentId]);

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
  onAsk: (carId: number) => void;
  screen: Screen;
  started: boolean;
}

export function Results({ screen, started, onAsk, ...cards }: ResultsProps) {
  const { others, bookableIds, waiting, onBook } = cards;
  return (
    <section className="results" aria-label="Pasujące auta">
      {cards.cars.length ? (
        <>
          <h2 className="results__title">Pasujące auta</h2>
          <Cards {...cards} />
          {others.length > 0 && (
            <OtherCars
              cars={others}
              bookableIds={bookableIds}
              waiting={waiting}
              onAsk={onAsk}
              onBook={onBook}
            />
          )}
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
