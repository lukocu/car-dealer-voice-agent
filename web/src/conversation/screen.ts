import type { AccessState, AccessView } from "./access.ts";
import type { ConversationState, ConversationView, Details } from "./conversation.ts";

/** `start` zaczyna rozmowę, a `check` tylko pyta serwer jeszcze raz. */
export interface Action {
  text: string;
  kind: "start" | "check";
}

export interface Notice {
  text: string;
  /** `null`, gdy klient nic tu nie zdziała. */
  action: Action | null;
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

/** Tych stanów czytnik nie ogłasza: zmieniają się co chwilę i zagłuszałyby asystenta. */
const NOT_ANNOUNCED: ReadonlySet<ConversationState> = new Set(["listening", "thinking", "speaking"]);

const DEFAULT_HINT = "Tu pojawią się auta, o których opowie asystent.";
const HINTS: Partial<Record<ConversationState, string>> = {
  connecting: "Zezwól na mikrofon, jeśli przeglądarka o to zapyta.",
  muted: "Włącz go, żeby asystent Cię słyszał.",
  speaking: "Możesz przerwać w każdej chwili.",
};

const NOTICES: Partial<Record<ConversationState, Notice>> = {
  denied: {
    text: "Bez mikrofonu asystent Cię nie usłyszy. Zezwól na niego w ustawieniach strony, obok jej adresu.",
    action: { text: "Spróbuj ponownie", kind: "start" },
  },
  error: { text: "Sprawdź internet i połącz się ponownie.", action: { text: "Połącz ponownie", kind: "start" } },
  ended: { text: "Dziękujemy za rozmowę.", action: { text: "Zacznij nową rozmowę", kind: "start" } },
};
const TIME_IS_UP = "Jedna rozmowa może trwać najwyżej 15 minut. Dziękujemy za rozmowę.";
const MICROPHONE_FAILED = {
  label: "Mikrofon nie działa",
  text: "Podłącz mikrofon albo sprawdź, czy nie używa go inny program.",
};
const CHECKING_LINK = "Sprawdzam link";

/** Powody, dla których nie można teraz zacząć rozmowy. */
const REFUSALS: Partial<Record<AccessState, Notice & { label: string }>> = {
  missing: {
    label: "Potrzebny jest link",
    text: "Rozmowę zaczyna się z linku od salonu. Otwórz cały link z wiadomości albo poproś o nowy.",
    action: null,
  },
  invalid: {
    label: "Ten link nie działa",
    text: "Sprawdź, czy otwarty jest cały link z wiadomości, albo poproś salon o nowy.",
    action: null,
  },
  expired: {
    label: "Link stracił ważność",
    text: "Link działa 14 dni. Poproś salon o nowy.",
    action: null,
  },
  used_up: {
    label: "Rozmowy są wykorzystane",
    text: "Z tego linku nie można już zacząć rozmowy. Poproś salon o nowy.",
    action: null,
  },
  busy: {
    label: "Link jest chwilowo zajęty",
    text: "Inna rozmowa z tego linku właśnie się zaczyna albo została przerwana. Spróbuj za kilka minut.",
    action: { text: "Sprawdź ponownie", kind: "check" },
  },
  offline: {
    label: "Brak połączenia z serwerem",
    text: "Sprawdź internet i spróbuj ponownie.",
    action: { text: "Spróbuj ponownie", kind: "check" },
  },
};

/** „Zostały 3 rozmowy”. Link ma ich najwyżej 5. */
export function describeRemaining({ state, remaining, trial }: AccessView): string | null {
  if (state !== "active") return null;
  if (trial) return "Rozmowa próbna. Nie zużywa żadnego linku.";
  if (remaining === null) return null;
  if (remaining === 1) return "Z tego linku została 1 rozmowa.";
  return remaining < 5
    ? `Z tego linku zostały ${remaining} rozmowy.`
    : `Z tego linku zostało ${remaining} rozmów.`;
}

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
  access: AccessView,
): Screen {
  const { state } = view;
  const refusal = REFUSALS[access.state];
  // Trwającej rozmowy link już nie dotyczy, a przerwane połączenie ma własny opis.
  const interrupted = state === "error" || state === "denied";
  if (refusal && (state === "start" || (interrupted && access.state !== "offline"))) {
    const { label, text, action } = refusal;
    return { label, hint: DEFAULT_HINT, notice: { text, action }, announcement: `${label}. ${text}` };
  }
  const failed = state === "denied" && view.microphoneFailed;
  const checking = access.state === "checking";
  const waiting = state === "start" && checking;
  const label = failed ? MICROPHONE_FAILED.label : waiting ? CHECKING_LINK : LABELS[state];
  const plain = NOTICES[state] ?? null;
  const timeIsUp = state === "ended" && view.endReason === "time_limit";
  const text = failed ? MICROPHONE_FAILED.text : timeIsUp ? TIME_IS_UP : plain?.text;
  let notice = plain && text ? { ...plain, text } : null;
  if (notice && state === "ended") {
    const more = refusal?.text ?? (access.trial ? null : describeRemaining(access));
    notice = {
      text: more ? `${notice.text} ${more}` : notice.text,
      // Przycisk wraca dopiero wtedy, gdy wiadomo, że można zacząć kolejną rozmowę.
      action: refusal ? refusal.action : checking ? null : notice.action,
    };
  }
  const more = notice?.text ?? (view.audioBlocked ? AUDIO_BLOCKED : null);
  return {
    label,
    hint: HINTS[state] ?? DEFAULT_HINT,
    notice,
    announcement: NOT_ANNOUNCED.has(state) ? (more ?? "") : more ? `${label}. ${more}` : label,
  };
}
