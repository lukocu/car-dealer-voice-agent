import { useCallback, useSyncExternalStore } from "react";

/** Telefon w pionie. Ten sam warunek jest w styles/screen.css i styles/card.css. */
export const PORTRAIT_PHONE = "(max-width: 899px) and (min-height: 501px), (max-width: 599px)";
export const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";

export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (listener: () => void) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", listener);
      return () => media.removeEventListener("change", listener);
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia(query).matches);
}
