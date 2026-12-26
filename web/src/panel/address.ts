import { useSyncExternalStore } from "react";

/** Otwarta rozmowa jest w adresie po znaku `#`, więc działa „wstecz” i odświeżenie strony. */
export const LIST_ADDRESS = "#/";
export const conversationAddress = (id: number) => `#/rozmowa/${id}`;

function readAddress(): number | null {
  const id = /^#\/rozmowa\/(\d{1,15})$/.exec(window.location.hash)?.[1];
  return id ? Number(id) : null;
}

function subscribe(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export const useOpenConversation = () => useSyncExternalStore(subscribe, readAddress);
