import type { ConversationState, ConversationView, Details } from "./conversation.ts";

export interface Notice {
  text: string;
  action: string;
}

export interface Screen {
  /** Stan słowami. */
  label: string;
  hint: string;
  /** Rozmowa stoi: komunikat zastępuje znak głosu i przyciski. */
  notice: Notice | null;
  /** Tekst dla czytnika ekranu. */
  announcement: string;
}

const LABELS: Record<ConversationState, string> = {
  start: "Gotowy do rozmowy",
  connecting: "Łączę",
  listening: "Słucham",
  muted: "Mikrofon wyłączony",
  thinking: "Sprawdzam auta",
  speaking: "Mówię",
  denied: "Brak zgody na mikrofon",
  error: "Połączenie przerwane",
  ended: "Rozmowa zakończona",
};

const DEFAULT_HINT = "Tu pojawią się auta, o których opowie asystent.";
const HINTS: Partial<Record<ConversationState, string>> = {
  connecting: "Zezwól na mikrofon, jeśli przeglądarka o to zapyta.",
  muted: "Włącz go, żeby asystent Cię słyszał.",
  speaking: "Możesz przerwać w każdej chwili.",
};

const NOTICES: Partial<Record<ConversationState, Notice>> = {
  denied: {
    text: "Bez mikrofonu asystent Cię nie usłyszy. Zezwól na niego w ustawieniach strony, obok jej adresu.",
    action: "Spróbuj ponownie",
  },
  error: { text: "Sprawdź internet i połącz się ponownie.", action: "Połącz ponownie" },
  ended: { text: "Dziękujemy za rozmowę.", action: "Zacznij nową rozmowę" },
};
const TIME_IS_UP = "Jedna rozmowa może trwać najwyżej 15 minut. Dziękujemy za rozmowę.";
const MICROPHONE_FAILED = {
  label: "Mikrofon nie działa",
  text: "Podłącz mikrofon albo sprawdź, czy nie używa go inny program.",
};
export const AUDIO_BLOCKED = "Przeglądarka zablokowała dźwięk.";

export interface DetailsSummary {
  title: string;
  rows: [label: string, value: string][];
  hint: string | null;
  /** Dla czytnika ekranu, bez numeru telefonu. */
  announcement: string;
}

export function describeDetails(details: Details): DetailsSummary {
  const toConfirm = details.state === "to_confirm";
  // Twarde spacje trzymają godzinę i numer w jednym wierszu.
  const [title, subject]: [string, DetailsSummary["rows"]] =
    details.kind === "drive"
      ? [
          toConfirm ? "Sprawdź dane" : "Jazda umówiona",
          [
            ["Auto", details.car],
            ["Termin", details.term.replace(/ (?=\d+:)/, "\u00a0")],
          ],
        ]
      : [toConfirm ? "Sprawdź prośbę" : "Prośba zapisana", [["Sprawa", details.matter]]];
  const rows: DetailsSummary["rows"] = [...subject, ["Imię", details.name]];
  const spoken = rows.map(([, value]) => value.replace("\u00a0", " ")).join(", ");
  if (toConfirm) rows.push(["Telefon", details.phone.replace(/(\d{3})(?=\d)/g, "$1\u00a0")]);
  return {
    title,
    rows,
    hint: toConfirm ? "Powiedz „tak”, jeśli wszystko się zgadza." : null,
    announcement: `${title}. ${spoken}.`,
  };
}

/** Wszystkie teksty stanu w jednym miejscu. */
export function describeScreen(
  view: Pick<ConversationView, "state" | "microphoneFailed" | "endReason" | "audioBlocked">,
): Screen {
  const { state } = view;
  const failed = state === "denied" && view.microphoneFailed;
  const label = failed ? MICROPHONE_FAILED.label : LABELS[state];
  const plain = NOTICES[state] ?? null;
  const timeIsUp = state === "ended" && view.endReason === "time_limit";
  const text = failed ? MICROPHONE_FAILED.text : timeIsUp ? TIME_IS_UP : plain?.text;
  const notice = plain && text ? { ...plain, text } : null;
  const more = notice?.text ?? (view.audioBlocked ? AUDIO_BLOCKED : null);
  return {
    label,
    hint: HINTS[state] ?? DEFAULT_HINT,
    notice,
    announcement: more ? `${label}. ${more}` : label,
  };
}
