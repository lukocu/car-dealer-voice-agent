import type { Car, CarPhoto } from "./conversation.ts";

export interface CarsMessage {
  version: number;
  cars: Car[];
  /** Lista „Posiadamy również:” pod kartami. */
  others: Car[];
}

type Fields = Record<string, unknown>;

const TEXTS = ["brand", "model", "version", "fuel", "transmission", "colour"] as const;
const NUMBERS = ["id", "year", "price_pln", "mileage_km", "power_hp"] as const;
const PHOTO_TEXTS = ["title", "author", "license", "changes"] as const;

export const isObject = (value: unknown): value is Fields =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export const isCount = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) >= 0;

const isWebLink = (value: unknown) => typeof value === "string" && value.startsWith("https://");

function isPhoto(value: unknown): value is CarPhoto {
  return (
    isObject(value) &&
    PHOTO_TEXTS.every((name) => typeof value[name] === "string") &&
    // Zdjęcie tylko z naszej strony, a linki tylko do zwykłych stron.
    typeof value.url === "string" &&
    value.url.startsWith("/photos/") &&
    isWebLink(value.license_url) &&
    isWebLink(value.source_url)
  );
}

function isCar(value: unknown): value is Car {
  return (
    isObject(value) &&
    TEXTS.every((name) => typeof value[name] === "string") &&
    NUMBERS.every((name) => isCount(value[name])) &&
    (value.photo === null || isPhoto(value.photo))
  );
}

const isCarList = (value: unknown): value is Car[] => Array.isArray(value) && value.every(isCar);

/** Zwraca `null`, gdy choć jedno pole się nie zgadza. Lepiej nie pokazać karty niż złe dane. */
export function parseCars(payload: string): CarsMessage | null {
  let message: unknown;
  try {
    message = JSON.parse(payload);
  } catch {
    return null;
  }
  if (!isObject(message)) return null;
  const { version, cars, others = [] } = message;
  if (!isCount(version) || !isCarList(cars) || !isCarList(others)) return null;
  return { version, cars, others };
}
