import type { Car } from "../conversation/conversation.ts";
import { CarButton } from "./CarButton.tsx";
import { CarPhoto, Credit } from "./CarPhoto.tsx";
import { carName, formatNumber } from "./carText.ts";
import { usePhoto } from "./usePhoto.ts";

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
  const name = carName(car);
  const photo = usePhoto(car, onBrokenPhoto);

  return (
    <article
      className="car-card"
      aria-label={name}
      aria-current={current || undefined}
      data-car-id={car.id}
    >
      <div className="car-photo" aria-busy={Boolean(photo.photo) && !photo.loaded}>
        <CarPhoto name={name} {...photo} />
        {photo.loaded && <span className="car-card__label">zdjęcie poglądowe</span>}
        {current && <span className="car-card__now">Teraz omawiane</span>}
      </div>
      <div className="car-card__body">
        <h3 className="car-card__name">{name}</h3>
        <p className="car-card__fact">
          {car.year} · {formatNumber(car.mileage_km)} km · {car.colour}
        </p>
        <p className="car-card__fact">
          {car.fuel} · {car.power_hp} KM · {car.transmission}
        </p>
        <p className="car-card__price">{formatNumber(car.price_pln)} zł</p>
        {onBook && (
          <CarButton
            className="button car-card__book"
            text="Umów jazdę"
            label={`Umów jazdę: ${name}`}
            waiting={waiting}
            onPress={() => onBook(car.id)}
          />
        )}
        {photo.photo && <Credit photo={photo.photo} />}
      </div>
    </article>
  );
}
