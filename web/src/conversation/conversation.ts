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
  captions: readonly Caption[];
  cars: readonly Car[];
}

/** Rozmowa niezależna od usługi: ekran nie wie, czy to LiveKit, czy test. */
export interface Conversation {
  getView(): ConversationView;
  subscribe(listener: () => void): () => void;
  start(): Promise<void>;
  end(): Promise<void>;
  toggleMute(): Promise<void>;
}

export const EMPTY_VIEW: ConversationView = {
  state: "start",
  muted: false,
  captions: [],
  cars: [],
};

/** Wspólna część obu wersji: przechowuje widok i powiadamia ekran. */
export class ViewStore {
  #view: ConversationView = EMPTY_VIEW;
  readonly #listeners = new Set<() => void>();

  readonly getView = (): ConversationView => this.#view;

  readonly subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  protected update(change: Partial<ConversationView>): void {
    this.#view = { ...this.#view, ...change };
    for (const listener of this.#listeners) listener();
  }
}

/** Kolejne wersje tej samej wypowiedzi zastępują tekst, a nie dodają wiersz. */
export function withCaption(captions: readonly Caption[], caption: Caption): Caption[] {
  return captions.some(({ id }) => id === caption.id)
    ? captions.map((old) => (old.id === caption.id ? caption : old))
    : [...captions, caption];
}
