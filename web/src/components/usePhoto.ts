import { useState } from "react";
import type { Car } from "../conversation/conversation.ts";

/** Zdjęcie auta na karcie i na liście. Zepsuty plik to to samo co brak zdjęcia. */
export function usePhoto({ photo }: Car, onBroken?: (url: string) => void) {
  // Wynik wczytywania dotyczy jednego pliku, więc nowe zdjęcie zaczyna od początku.
  const [result, setResult] = useState<{ url: string; ok: boolean } | null>(null);
  const loaded = result && result.url === photo?.url ? result.ok : null;
  return {
    photo: loaded === false ? null : photo,
    loaded: loaded === true,
    onLoad: (url: string) => setResult({ url, ok: true }),
    onError: (url: string) => {
      setResult({ url, ok: false });
      onBroken?.(url);
    },
  };
}
