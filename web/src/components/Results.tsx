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

function Cards({ cars, currentId }: { cars: readonly Car[]; currentId: number | null }) {
  const list = useRef<HTMLDivElement>(null);
  const [broken, setBroken] = useState<readonly string[]>([]);
  const hasLinks = cars.some(({ photo }) => photo && !broken.includes(photo.url));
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
      // Bez linków do zdjęć klawiatura nie miałaby jak przewinąć kart.
      {...(!hasLinks && { tabIndex: 0, role: "group", "aria-label": "Karty" })}
    >
      {cars.map((car) => (
        <CarCard
          key={car.id}
          car={car}
          current={car.id === currentId}
          onBrokenPhoto={(url) => setBroken((urls) => [...urls, url])}
        />
      ))}
    </div>
  );
}

interface ResultsProps {
  cars: readonly Car[];
  currentId: number | null;
  screen: Screen;
  started: boolean;
}

export function Results({ cars, currentId, screen, started }: ResultsProps) {
  return (
    <section className="results" aria-label="Pasujące auta">
      {cars.length ? (
        <>
          <h2 className="results__title">Pasujące auta</h2>
          <Cards cars={cars} currentId={currentId} />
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
