import { type RefObject, useLayoutEffect, useRef } from "react";

/**
 * Gdy znika przycisk z zaznaczeniem, zaznaczenie przechodzi na główny przycisk nowego stanu.
 * Główny przycisk ma atrybut `data-main`.
 */
export function useKeptFocus(app: RefObject<HTMLElement | null>) {
  const focused = useRef<HTMLElement | null>(null);

  useLayoutEffect(() => {
    if (!focused.current || document.activeElement !== document.body) return;
    // Po obróceniu telefonu przycisk zostaje, ale zmienia miejsce i traci zaznaczenie.
    const target = focused.current.isConnected
      ? focused.current
      : app.current?.querySelector<HTMLElement>("[data-main]");
    target?.focus({ preventScroll: true });
  });

  return {
    onFocus: (event: { target: EventTarget }) => {
      focused.current = event.target as HTMLElement;
    },
    onBlur: () => {
      focused.current = null;
    },
  };
}
