/** Napisy panelu. Daty są zawsze w czasie salonu, także gdy telefon ma inną strefę. */
import type { Level, Reason } from "./api.ts";

const TIME_ZONE = "Europe/Warsaw";
const format = (options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("pl-PL", { timeZone: TIME_ZONE, ...options });

const DAY = format({ weekday: "long", day: "numeric", month: "long" });
const SHORT_DAY = format({ weekday: "short", day: "numeric", month: "short" });
const TIME = format({ hour: "numeric", minute: "2-digit" });
const DATE_PARTS = format({ year: "numeric", month: "numeric", day: "numeric" });

/** Numer kolejnego dnia w kalendarzu salonu. Różnica dwóch numerów to liczba dni. */
function dayNumber(date: Date): number {
  const parts = Object.fromEntries(DATE_PARTS.formatToParts(date).map(({ type, value }) => [type, Number(value)]));
  return Date.UTC(parts.year!, parts.month! - 1, parts.day!) / 86_400_000;
}

const capitalize = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** „Dzisiaj”, „Wczoraj” albo np. „Poniedziałek, 5 stycznia”. */
export function dayText(at: string, now: Date): string {
  const date = new Date(at);
  const daysAgo = dayNumber(now) - dayNumber(date);
  if (daysAgo === 0) return "Dzisiaj";
  return daysAgo === 1 ? "Wczoraj" : capitalize(DAY.format(date));
}

export const timeText = (at: string) => TIME.format(new Date(at));

/** Np. „pon., 5 sty, 10:00” na listę. */
export const shortTermText = (at: string) => `${SHORT_DAY.format(new Date(at))}, ${timeText(at)}`;

/** Np. „Poniedziałek, 5 stycznia, 10:00”. */
export const termText = (at: string) => `${capitalize(DAY.format(new Date(at)))}, ${timeText(at)}`;

export function lengthText(startedAt: string, endedAt: string): string {
  const seconds = Math.max(0, Math.round((Date.parse(endedAt) - Date.parse(startedAt)) / 1000));
  return seconds < 60 ? `${seconds} s` : `${Math.round(seconds / 60)} min`;
}

/** „500 100 200” z twardymi spacjami, żeby numer nie łamał się w wierszu. */
export const phoneText = (phone: string) => phone.replace(/(\d{3})(?=\d)/g, "$1\u00a0");

export const LEVEL_TEXT: Record<Level, string> = {
  hot: "Gorący",
  warm: "Ciepły",
  cold: "Zimny",
  unclear: "Za mało danych",
};

export const REASON_TEXT: Record<Reason, string> = {
  price: "Za wysoka cena",
  no_car: "Brak pasującego auta",
  no_slot: "Brak pasującego terminu",
  thinking: "Zastanawia się",
  wants_person: "Woli rozmowę z pracownikiem",
  only_asking: "Tylko pytał",
  cut_off: "Rozmowa się urwała",
  not_said: "Nie podano powodu",
  other: "Inny powód",
};
