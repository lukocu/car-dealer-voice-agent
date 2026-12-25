import { expect, test } from "vitest";
import { parseCars } from "./cars.ts";
import { CAR } from "./testData.ts";

const message = (car: object) => JSON.stringify({ version: 1, cars: [car] });

test("przyjmuje auto ze zdjęciem i bez zdjęcia", () => {
  const cars = [CAR, { ...CAR, id: 2, photo: null }];

  expect(parseCars(JSON.stringify({ version: 3, cars }))).toEqual({ version: 3, cars });
});

test.each([
  ["to nie JSON", "{"],
  ["pusta wartość", "null"],
  ["brak wersji", JSON.stringify({ cars: [] })],
  ["auta to nie lista", JSON.stringify({ version: 1, cars: {} })],
  ["cena jako tekst", message({ ...CAR, price_pln: "52000" })],
  ["ujemna cena", message({ ...CAR, price_pln: -1 })],
  ["brak koloru", message({ ...CAR, colour: undefined })],
  ["brak pola zdjęcia", message({ ...CAR, photo: undefined })],
  ["zdjęcie z obcej strony", message({ ...CAR, photo: { ...CAR.photo, url: "https://x.pl/a.jpg" } })],
  ["link ze skryptem", message({ ...CAR, photo: { ...CAR.photo, source_url: "javascript:alert(1)" } })],
])("odrzuca złe dane: %s", (_, payload) => {
  expect(parseCars(payload)).toBeNull();
});
