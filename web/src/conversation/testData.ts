import type { Car } from "./conversation.ts";

/** Wymyślone auto do testów. */
export const CAR: Car = {
  id: 1,
  brand: "Nissan",
  model: "Qashqai",
  version: "Acenta",
  year: 2015,
  price_pln: 52000,
  mileage_km: 70403,
  power_hp: 115,
  fuel: "benzyna",
  transmission: "manualna",
  colour: "biały",
  photo: {
    url: "/photos/nissan-qashqai.jpg",
    title: "Nissan Qashqai",
    author: "Jan Testowy",
    license: "CC BY 2.0",
    license_url: "https://creativecommons.org/licenses/by/2.0/",
    source_url: "https://example.com/zdjecie",
    changes: "przycięte",
  },
};
