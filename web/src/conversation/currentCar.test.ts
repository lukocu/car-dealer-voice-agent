import { expect, test } from "vitest";
import type { Caption, Car } from "./conversation.ts";
import { findCurrentCar, findVisibleCars } from "./currentCar.ts";
import { CAR } from "./testData.ts";

const car = (id: number, brand: string, model: string): Car => ({ ...CAR, id, brand, model });
const says = (text: string, speaker: Caption["speaker"] = "agent"): Caption => ({ id: text, speaker, text });

const CARS = [
  car(1, "Peugeot", "2008"),
  car(2, "Peugeot", "3008"),
  car(3, "Ford", "Kuga"),
  car(4, "Škoda", "Fabia"),
  car(5, "Mazda", "CX-5"),
  car(6, "Mercedes-Benz", "Klasa S"),
  car(7, "BMW", "Seria 3"),
  car(8, "Volvo", "XC 60"),
  car(9, "Mazda", "3"),
  car(10, "Nissan", "Qashqai"),
];
const find = (...captions: Caption[]) => findCurrentCar({ captions, cars: CARS, captionsBeforeCars: 0 });

test.each([
  ["Peugeot 2008 z 2015 roku kosztuje 34 700 zł.", 1],
  ["Peugeot 2008 kosztuje 34 700 zł. Peugeot 3008 z 2008 roku", 2],
  ["Kugę można obejrzeć w salonie", 3],
  ["Skoda Fabia i jej wyposażenie", 4],
  ["O Škodzie Fabii", 4],
  ["Mazda CX5", 5],
  ["Mercedes Klasa S", 6],
  ["Mercedesa-Benz Klasy S", 6],
  ["BMW Serii 3", 7],
  ["Volvo XC60", 8],
  ["Mazda 3 z 2016 roku", 9],
  ["Nissana Qashqaia", 10],
])("rozpoznaje auto: %s", (text, id) => {
  expect(find(says(text))).toBe(id);
});

test.each(["Już sprawdzam.", "Ma 3 lata i jest z 2008 roku", "Ford Mondeo", "Mazda 300", "Peugeot"])(
  "nie zgaduje auta: %s",
  (text) => {
    expect(find(says(text))).toBeNull();
  },
);

test("ramka zostaje, gdy agent mówi o czym innym, i idzie za jego słowami, a nie klienta", () => {
  const kuga = says("Ford Kuga kosztuje 57 000 zł.");
  expect(find(kuga, says("A Fabia?", "client"), says("Które auto Państwa interesuje?"))).toBe(3);
  expect(find(kuga, says("Fabia ma 90 koni"))).toBe(4);
  expect(find(kuga, says("Fabia ma 90 koni"), says("Wracając do Kugi"))).toBe(3);
});

test("napisy sprzed nowych kart nie wskazują auta", () => {
  const captions = [says("Ford Kuga kosztuje 57 000 zł."), says("Już sprawdzam.")];
  expect(findCurrentCar({ captions, cars: CARS, captionsBeforeCars: 2 })).toBeNull();
});

test("karty pojawiają się z nazwami aut, w kolejności wyniku, i zostają", () => {
  const old = car(99, "Kia", "Ceed");
  const visible = (visibleCars: readonly Car[], ...captions: Caption[]) =>
    findVisibleCars({ captions, cars: CARS, captionsBeforeCars: 1, visibleCars }).map(({ id }) => id);
  const before = says("Ford Kuga");

  expect(visible([old], before, says("Mam trzy auta."), says("Kuga", "client"))).toEqual([99]);
  expect(visible([old], before, says("Skoda Fabia"))).toEqual([4]);
  expect(visible([CARS[3]!], before, says("Tańsza jest Kuga"))).toEqual([3, 4]);
});

test("te same auta w nowej wiadomości to te same karty", () => {
  const copies = (...ids: number[]) => ids.map((id) => ({ ...CARS[id - 1]!, price_pln: 1 }));
  const visible = (cars: Car[], visibleCars: Car[], ...captions: Caption[]) =>
    findVisibleCars({ captions, cars, captionsBeforeCars: 0, visibleCars });

  // Same dane aut mogły się zmienić, więc liczy się nowa wiadomość.
  const same = copies(1, 3);
  expect(visible(same, [CARS[0]!, CARS[2]!])).toBe(same);

  // Auto z listy czeka na swoją nazwę, a poprzednie dodane na zamianę.
  const swapped = copies(1, 3, 4);
  const before = [CARS[0]!, CARS[2]!, CARS[4]!];
  expect(visible(swapped, before)).toBe(before);
  expect(visible(swapped, before, says("Skoda Fabia kosztuje 30 000 zł."))).toBe(swapped);
});
