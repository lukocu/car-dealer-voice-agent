import type { Car, ConversationView } from "./conversation.ts";

// Bez znaków diakrytycznych: „Škoda” i „Skoda” to ta sama nazwa.
const simplify = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

const splitWords = (text: string) => simplify(text).match(/[\p{L}\p{N}]+/gu) ?? [];

/** Nazwy się odmieniają: „Kuga” to też „Kugę”, a „Qashqai” to „Qashqaia”. */
function wordPattern(word: string): string {
  if (word.length < 3 || /\p{N}/u.test(word)) return word;
  return `${word.replace(/[aeiouy]$/, "")}\\p{L}{0,3}`;
}

/** Sam model wystarcza tylko wtedy, gdy nie pomyli się z rokiem ani zwykłym słowem. */
function namePattern({ brand, model }: Pick<Car, "brand" | "model">): RegExp {
  const [firstBrand = "", ...moreBrand] = splitWords(brand);
  const models = splitWords(model);
  const fullName = [
    wordPattern(firstBrand),
    ...moreBrand.map((word) => `(?:${wordPattern(word)})?`),
    ...models.map(wordPattern),
  ].join("[\\s-]*");
  const [only = ""] = models;
  const alone = models.length === 1 && /^\p{L}{4,}$/u.test(only) ? `|${wordPattern(only)}` : "";
  return new RegExp(`(?<![\\p{L}\\p{N}])(?:${fullName}${alone})(?![\\p{L}\\p{N}])`, "gu");
}

type SpokenResult = Pick<ConversationView, "captions" | "cars" | "captionsBeforeCars">;

const hasCar = (cars: readonly Car[], { id }: Car) => cars.some((car) => car.id === id);

/** To samo auto przychodzi w każdej wiadomości jako nowy obiekt, więc liczy się jego numer. */
export const hasSameCars = (one: readonly Car[], other: readonly Car[]) =>
  one.length === other.length && one.every((car) => hasCar(other, car));

/** Auta na ekranie. Karta pojawia się z nazwą auta w głosie, a poprzedni wynik czeka na pierwszą. */
export function findVisibleCars(view: SpokenResult & Pick<ConversationView, "visibleCars">): readonly Car[] {
  const { captions, cars, captionsBeforeCars, visibleCars } = view;
  if (hasSameCars(cars, visibleCars)) return cars;
  const spoken = captions
    .slice(captionsBeforeCars)
    .filter(({ speaker }) => speaker === "agent")
    .map(({ text }) => simplify(text));
  const named = cars.filter((car) => spoken.some((text) => text.search(namePattern(car)) >= 0));
  if (!named.length) return visibleCars;
  const visible = cars.filter((car) => named.includes(car) || hasCar(visibleCars, car));
  return visible.length === cars.length ? cars : visible;
}

/** Auto, którego nazwę agent powiedział jako ostatnią. Liczą się napisy, które już wybrzmiały. */
export function findCurrentCar(view: SpokenResult): number | null {
  const patterns = view.cars.map((car) => ({ id: car.id, pattern: namePattern(car) }));
  for (const { speaker, text } of view.captions.slice(view.captionsBeforeCars).reverse()) {
    if (speaker !== "agent") continue;
    const simple = simplify(text);
    let current: { id: number; position: number } | null = null;
    for (const { id, pattern } of patterns) {
      const position = [...simple.matchAll(pattern)].at(-1)?.index ?? -1;
      if (position > (current?.position ?? -1)) current = { id, position };
    }
    if (current) return current.id;
  }
  return null;
}
