import saved from "../../../docs/raport-zaufanie/results.json";
import savedSecondMistakes from "../../../docs/raport-zaufanie/runda-2/bledy.json";
import savedSecond from "../../../docs/raport-zaufanie/runda-2/results.json";
import savedThirdMistakes from "../../../docs/raport-zaufanie/runda-3/bledy.json";
import savedThird from "../../../docs/raport-zaufanie/runda-3/results.json";
import savedFourthMistakes from "../../../docs/raport-zaufanie/runda-4/bledy.json";
import savedFourth from "../../../docs/raport-zaufanie/runda-4/results.json";
import savedFifthMistakes from "../../../docs/raport-zaufanie/runda-5/bledy.json";
import savedFifth from "../../../docs/raport-zaufanie/runda-5/results.json";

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

/** Testy od drugiego do piątego, każdy tylko jednej wersji asystenta. */
export type LaterResults = Omit<typeof savedSecond, "rozmowy_poprawne"> & { rozmowy_poprawne: Record<string, number> };
export const second: LaterResults = savedSecond;
export const third: LaterResults = savedThird;
export const fourth: LaterResults = savedFourth;
export const fifth: LaterResults = savedFifth;

/** Opisy niepoprawnych rozmów jednego testu. Klucz to nazwa rozmowy. */
export interface Mistakes {
  asystent: Record<string, string>;
  kontrola: Record<string, string>;
}
export const secondMistakes: Mistakes = savedSecondMistakes;
export const thirdMistakes: Mistakes = savedThirdMistakes;
export const fourthMistakes: Mistakes = savedFourthMistakes;
export const fifthMistakes: Mistakes = savedFifthMistakes;

/** Ten sam próg ma `probe/trust/rules.py`. */
export const LEAST_CORRECT = 0.9;

export const VARIANTS: readonly { key: VariantName; name: string; model: string }[] = [
  { key: "obecny", name: "Obecny agent", model: "Gemini 3.5 Flash-Lite" },
  { key: "bez-blokad", name: "Bez blokad", model: "Gemini 3.5 Flash-Lite" },
  { key: "tanszy", name: "Tańszy model", model: "Gemini 3.1 Flash-Lite" },
  { key: "mocniejszy", name: "Mocniejszy model", model: "Gemini 3.8 Flash" },
];

export const severe = (one: Pick<VariantResult, "grozne_bledy">): number =>
  one.grozne_bledy.ceny + one.grozne_bledy.terminy + one.grozne_bledy.zgoda;
