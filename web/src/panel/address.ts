import { useSyncExternalStore } from "react";

/** Otwarta rozmowa albo zakładka jest w adresie po znaku `#`, więc działa „wstecz” i odświeżenie strony. */
export const LIST_ADDRESS = "#/";
export const LINKS_ADDRESS = "#/linki";
export const conversationAddress = (id: number) => `#/rozmowa/${id}`;

/** Numer otwartej rozmowy, zakładka „Linki” albo sama lista. */
export type Place = number | "links" | null;
export const placeAddress = (place: number | "links") =>
  place === "links" ? LINKS_ADDRESS : conversationAddress(place);

/** Kod jest po znaku `#`, więc nie trafia do serwera ani do jego logu. */
export const accessLink = (origin: string, code: string) => `${origin}/#kod=${code}`;

/** Pod takim adresem strona otwiera się tylko na tym samym komputerze. */
export const isOnlyHere = (hostname: string) => ["localhost", "127.0.0.1", "[::1]"].includes(hostname);

function readAddress(): Place {
  if (window.location.hash === LINKS_ADDRESS) return "links";
  const id = /^#\/rozmowa\/(\d{1,15})$/.exec(window.location.hash)?.[1];
  return id ? Number(id) : null;
}

function subscribe(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export const usePlace = () => useSyncExternalStore(subscribe, readAddress);
