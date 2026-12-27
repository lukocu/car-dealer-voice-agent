import type { Car } from "../conversation/conversation.ts";
import { CarButton } from "./CarButton.tsx";
import { CarPhoto, Credit } from "./CarPhoto.tsx";
import { carName, formatNumber } from "./carText.ts";
import { usePhoto } from "./usePhoto.ts";

interface OtherCarsProps {
  cars: readonly Car[];
  /** Auta, które agent zna i o których można teraz rozmawiać. */
  bookableIds: readonly number[];
  waiting: boolean;
  onAsk: (carId: number) => void;
  onBook: (carId: number) => void;
}

/** Spokojniejsza niż karty: nie wskazuje auta, o którym mowa, i nie ma zielonych przycisków. */
export function OtherCars({ cars, bookableIds, ...actions }: OtherCarsProps) {
  return (
    <section className="others" aria-labelledby="others-title">
      <h2 id="others-title" className="others__title">
        Posiadamy również:
      </h2>
      <p className="others__note">Zdjęcia poglądowe</p>
      <ul className="others__list">
        {cars.map((car) => (
          <OtherCar key={car.id} car={car} active={bookableIds.includes(car.id)} {...actions} />
        ))}
      </ul>
    </section>
  );
}

interface OtherCarProps extends Pick<OtherCarsProps, "waiting" | "onAsk" | "onBook"> {
  car: Car;
  active: boolean;
}

function OtherCar({ car, active, waiting, onAsk, onBook }: OtherCarProps) {
  const name = carName(car);
  const photo = usePhoto(car);

  return (
    <li className="other-car" data-car-id={car.id}>
      <div className="car-photo" aria-busy={Boolean(photo.photo) && !photo.loaded}>
        <CarPhoto name={name} lazy {...photo} />
      </div>
      <div className="other-car__body">
        <h3 className="other-car__name">{name}</h3>
        <p className="other-car__price">{formatNumber(car.price_pln)} zł</p>
        <p className="other-car__fact">
          {car.year} · {formatNumber(car.mileage_km)} km · {car.fuel}
        </p>
        {active && (
          <div className="other-car__buttons">
            <CarButton
              className="quiet-button"
              text="Zapytaj"
              label={`Zapytaj: ${name}`}
              waiting={waiting}
              onPress={() => onAsk(car.id)}
            />
            <CarButton
              className="quiet-button"
              text="Umów jazdę"
              label={`Umów jazdę: ${name}`}
              waiting={waiting}
              onPress={() => onBook(car.id)}
            />
          </div>
        )}
        {photo.photo && <Credit photo={photo.photo} />}
      </div>
    </li>
  );
}
