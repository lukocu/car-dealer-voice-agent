import { type RefObject, useLayoutEffect, useRef } from "react";

/** Usunięty przycisk nadal ma swój dawny element auta. */
function findCarButton(app: HTMLElement | null, removed: HTMLElement) {
  const id = removed.closest<HTMLElement>("[data-car-id]")?.dataset.carId;
  return id ? app?.querySelector<HTMLElement>(`[data-car-id="${id}"] button`) : null;
}

/**
 * Gdy znika przycisk z zaznaczeniem, zaznaczenie przechodzi na główny przycisk nowego stanu.
 * Główny przycisk ma atrybut `data-main`. Auto może też przejść z listy na kartę albo z powrotem.
 * Wtedy zaznaczenie idzie za nim, bo ma ono w obu miejscach ten sam `data-car-id`.
 */
export function useKeptFocus(app: RefObject<HTMLElement | null>) {
  const focused = useRef<HTMLElement | null>(null);

  useLayoutEffect(() => {
    if (!focused.current || document.activeElement !== document.body) return;
    // Po obróceniu telefonu przycisk zostaje, ale zmienia miejsce i traci zaznaczenie.
    const target = focused.current.isConnected
      ? focused.current
      : (findCarButton(app.current, focused.current) ??
        app.current?.querySelector<HTMLElement>("[data-main]"));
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
