import saved from "../../../docs/raport-zaufanie/results.json";

type VoiceName = "google" | "elevenlabs";

/** Wynik odsłuchu w ciemno. Przed odsłuchem w pliku jest `null`. */
export interface Listening {
  wygrane: Record<VoiceName | "bez_roznicy", number>;
  bledy_wymowy: Record<VoiceName, number>;
  pierwszy_fragment_s: Record<VoiceName, number>;
  cisza_na_poczatku_s: Record<VoiceName, number>;
}

type Saved = typeof saved;

export type Results = Omit<Saved, "glosy"> & {
  glosy: Omit<Saved["glosy"], "odsluch"> & { odsluch: Listening | null };
};

export type VariantName = keyof Saved["warianty"];
export type VariantResult = Saved["warianty"][VariantName];

/** Liczby są w pliku od `probe/trust/score.py`. Strona dołącza je przy budowaniu. */
export const results: Results = saved;

/** Ten sam próg ma `probe/trust/rules.py`. */
export const LEAST_CORRECT = 0.9;

export const VARIANTS: readonly { key: VariantName; name: string; model: string }[] = [
  { key: "obecny", name: "Obecny agent", model: "Gemini 3.5 Flash-Lite" },
  { key: "bez-blokad", name: "Bez blokad", model: "Gemini 3.5 Flash-Lite" },
  { key: "tanszy", name: "Tańszy model", model: "Gemini 3.1 Flash-Lite" },
  { key: "mocniejszy", name: "Mocniejszy model", model: "Gemini 3.8 Flash" },
];

export const severe = (one: VariantResult): number =>
  one.grozne_bledy.ceny + one.grozne_bledy.terminy + one.grozne_bledy.zgoda;
