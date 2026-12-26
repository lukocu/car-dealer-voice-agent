import { findVisibleCars } from "./currentCar.ts";

export type ConversationState =
  | "start"
  | "connecting"
  | "listening"
  | "muted"
  | "thinking"
  | "speaking"
  | "denied"
  | "error"
  | "ended";

export interface Caption {
  id: string;
  speaker: "agent" | "client";
  text: string;
}

export interface CarPhoto {
  url: string;
  title: string;
  author: string;
  license: string;
  license_url: string;
  source_url: string;
  changes: string;
}

export interface Car {
  id: number;
  brand: string;
  model: string;
  version: string;
  year: number;
  price_pln: number;
  mileage_km: number;
  power_hp: number;
  fuel: string;
  transmission: string;
  colour: string;
  photo: CarPhoto | null;
}

/** To, co widać na ekranie. Każda zmiana tworzy nowy obiekt. */
export interface ConversationView {
  state: ConversationState;
  muted: boolean;
  /** W stanie `denied`: zgoda nie pomoże, bo mikrofonu brakuje albo nie działa. */
  microphoneFailed: boolean;
  /** Przeglądarka czeka na kliknięcie, zanim puści głos agenta. */
  audioBlocked: boolean;
  captions: readonly Caption[];
  /** Ostatni wynik szukania. Agent mógł jeszcze nie powiedzieć o wszystkich autach. */
  cars: readonly Car[];
  /** Karty na ekranie. */
  visibleCars: readonly Car[];
  /** Tyle napisów było, gdy pojawiły się obecne karty. Wcześniejsze mówiły o innym wyniku. */
  captionsBeforeCars: number;
}

/** Rozmowa niezależna od usługi: ekran nie wie, czy to LiveKit, czy test. */
export interface Conversation {
  getView(): ConversationView;
  subscribe(listener: () => void): () => void;
  start(): Promise<void>;
  end(): Promise<void>;
  toggleMute(): Promise<void>;
  enableAudio(): Promise<void>;
}

export const EMPTY_VIEW: ConversationView = {
  state: "start",
  muted: false,
  microphoneFailed: false,
  audioBlocked: false,
  captions: [],
  cars: [],
  visibleCars: [],
  captionsBeforeCars: 0,
};

// Krótka cisza między zdaniami agenta to jeszcze nie koniec wypowiedzi.
export const SILENCE_MS = 1000;
const SILENT: readonly ConversationState[] = ["listening", "muted"];
const FINISHED: readonly ConversationState[] = ["denied", "error", "ended"];

/** Wspólna część obu wersji: przechowuje widok, odsłania karty i powiadamia ekran. */
export class ViewStore {
  #view: ConversationView = EMPTY_VIEW;
  #silence: ReturnType<typeof setTimeout> | undefined;
  readonly #listeners = new Set<() => void>();

  readonly getView = (): ConversationView => this.#view;

  readonly subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  protected update(change: Partial<ConversationView>): void {
    const view = { ...this.#view, ...change };
    view.visibleCars = FINISHED.includes(view.state) ? view.cars : findVisibleCars(view);
    this.#view = view;
    this.#showRestAfterSilence();
    for (const listener of this.#listeners) listener();
  }

  /** Klient przerwał albo nazwy nie udało się rozpoznać: żadna karta nie może przepaść. */
  #showRestAfterSilence(): void {
    const { state, cars, visibleCars } = this.#view;
    if (SILENT.includes(state) && visibleCars !== cars) {
      this.#silence ??= setTimeout(() => this.update({ visibleCars: this.#view.cars }), SILENCE_MS);
    } else {
      clearTimeout(this.#silence);
      this.#silence = undefined;
    }
  }
}

/** Kolejne wersje tej samej wypowiedzi zastępują tekst, a nie dodają wiersz. */
export function withCaption(captions: readonly Caption[], caption: Caption): Caption[] {
  return captions.some(({ id }) => id === caption.id)
    ? captions.map((old) => (old.id === caption.id ? caption : old))
    : [...captions, caption];
}
