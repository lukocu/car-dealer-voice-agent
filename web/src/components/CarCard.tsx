import { useState } from "react";
import type { Car, CarPhoto } from "../conversation/conversation.ts";

const number = new Intl.NumberFormat("pl-PL", { useGrouping: "always" });

// Osobna karta przeglądarki, żeby kliknięcie nie przerwało rozmowy.
const CreditLink = ({ href, text }: { href: string; text: string }) => (
  <a href={href} target="_blank" rel="noopener">
    {text}
  </a>
);

const Credit = ({ photo }: { photo: CarPhoto }) => (
  <p className="car-card__credit" title={photo.changes}>
    Fot. <CreditLink href={photo.source_url} text={photo.author} />,{" "}
    <CreditLink href={photo.license_url} text={photo.license} />, zmienione
  </p>
);

const MissingPhoto = () => (
  <div className="car-card__missing">
    <svg viewBox="0 0 48 24" aria-hidden="true">
      <path d="M8 18H4v-5l5-2 6-6h14l7 6 8 2v5h-4M16 18h16M15 5v6h21" />
      <circle cx="12" cy="18" r="4" />
      <circle cx="36" cy="18" r="4" />
    </svg>
    Brak zdjęcia
  </div>
);

interface CarCardProps {
  car: Car;
  current: boolean;
  onBrokenPhoto: (url: string) => void;
  /** Brak oznacza, że tym autem nie można teraz umówić jazdy, więc nie ma przycisku. */
  onBook?: (carId: number) => void;
  /** Połączenie wraca. Przycisk zostaje na miejscu, ale nic nie robi. */
  waiting: boolean;
}

export function CarCard({ car, current, onBrokenPhoto, onBook, waiting }: CarCardProps) {
  const name = `${car.brand} ${car.model}`;
  const url = car.photo?.url;
  // Wynik wczytywania dotyczy jednego pliku, więc nowe zdjęcie zaczyna od początku.
  const [result, setResult] = useState<{ url: string; ok: boolean } | null>(null);
  const loaded = result && result.url === url ? result.ok : null;
  const photo = loaded === false ? null : car.photo;

  return (
    <article
      className="car-card"
      aria-label={name}
      aria-current={current || undefined}
      data-car-id={car.id}
    >
      <div className="car-card__photo" aria-busy={Boolean(photo) && !loaded}>
        {photo ? (
          <>
            {!loaded && <div className="car-card__missing car-card__loading">Wczytuję auto</div>}
            <img
              src={photo.url}
              alt={`${name}, zdjęcie poglądowe`}
              hidden={!loaded}
              onLoad={() => setResult({ url: photo.url, ok: true })}
              onError={() => {
                setResult({ url: photo.url, ok: false });
                onBrokenPhoto(photo.url);
              }}
            />
            {loaded && <span className="car-card__label">zdjęcie poglądowe</span>}
          </>
        ) : (
          <MissingPhoto />
        )}
        {current && <span className="car-card__now">Teraz omawiane</span>}
      </div>
      <div className="car-card__body">
        <h3 className="car-card__name">{name}</h3>
        <p className="car-card__fact">
          {car.year} · {number.format(car.mileage_km)} km · {car.colour}
        </p>
        <p className="car-card__fact">
          {car.fuel} · {car.power_hp} KM · {car.transmission}
        </p>
        <p className="car-card__price">{number.format(car.price_pln)} zł</p>
        {onBook && (
          <button
            type="button"
            className="button car-card__book"
            aria-label={`Umów jazdę: ${name}`}
            // Zwykłe wyłączenie zabrałoby zaznaczenie z klawiatury.
            aria-disabled={waiting || undefined}
            onClick={() => waiting || onBook(car.id)}
          >
            Umów jazdę
          </button>
        )}
        {photo && <Credit photo={photo} />}
      </div>
    </article>
  );
}
