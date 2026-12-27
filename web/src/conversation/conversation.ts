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

export interface DriveFields {
  kind: "drive";
  car_id: number;
  car: string;
  /** Gotowy tekst dnia i godziny. */
  term: string;
  name: string;
}

export interface ContactFields {
  kind: "contact";
  /** W jakiej sprawie pracownik ma się skontaktować. */
  matter: string;
  name: string;
}

/** Numer telefonu jest tylko przed zapisem, żeby klient go sprawdził. */
type Checked<Fields> = (Fields & { state: "to_confirm"; phone: string }) | (Fields & { state: "saved" });

export type Drive = Checked<DriveFields>;
export type Contact = Checked<ContactFields>;
/** Jazda próbna albo prośba o kontakt: na ekranie jest najwyżej jedna z nich. */
export type Details = Drive | Contact;

/** Powód końca, który podał agent. */
export type EndReason = "time_limit";

/** To, co widać na ekranie. Każda zmiana tworzy nowy obiekt. */
export interface ConversationView {
  state: ConversationState;
  muted: boolean;
  /** W stanie `denied`: zgoda nie pomoże, bo mikrofonu brakuje albo nie działa. */
  microphoneFailed: boolean;
  /** W stanie `ended`: `null`, gdy rozmowę skończył klient. */
  endReason: EndReason | null;
  /** Przeglądarka czeka na kliknięcie, zanim puści głos agenta. */
  audioBlocked: boolean;
  captions: readonly Caption[];
  /** Ostatni wynik szukania. Agent mógł jeszcze nie powiedzieć o wszystkich autach. */
  cars: readonly Car[];
  /** Karty na ekranie. */
  visibleCars: readonly Car[];
  /** Tyle napisów było, gdy pojawiły się obecne karty. Wcześniejsze mówiły o innym wyniku. */
  captionsBeforeCars: number;
  /** Auta z tej rozmowy. Karty z poprzedniej zostają na ekranie, ale agent ich nie zna. */
  knownIds: readonly number[];
  details: Details | null;
}

/** Rozmowa niezależna od usługi: ekran nie wie, czy to LiveKit, czy test. */
export interface Conversation {
  getView(): ConversationView;
  subscribe(listener: () => void): () => void;
  start(): Promise<void>;
  end(): Promise<void>;
  toggleMute(): Promise<void>;
  enableAudio(): Promise<void>;
  /** Agent zaczyna umawiać jazdę próbną tym autem. */
  bookDrive(carId: number): Promise<void>;
}

export const EMPTY_VIEW: ConversationView = {
  state: "start",
  muted: false,
  microphoneFailed: false,
  endReason: null,
  audioBlocked: false,
  captions: [],
  cars: [],
  visibleCars: [],
  captionsBeforeCars: 0,
  knownIds: [],
  details: null,
};

// Krótka cisza między zdaniami agenta to jeszcze nie koniec wypowiedzi.
export const SILENCE_MS = 1000;
const SILENT: readonly ConversationState[] = ["listening", "muted"];
export const FINISHED: readonly ConversationState[] = ["denied", "error", "ended"];

const HIDDEN_PHONE = "••• ••• •••";

/** Klient mógł podać numer z przerwami, np. „601 234, 045”. */
const phonePattern = (phone: string) => new RegExp([...phone].join("[\\s,.-]*"), "g");

function hidePhones(captions: readonly Caption[], phones: ReadonlySet<string>): readonly Caption[] {
  const hidden = captions.map((caption) => {
    let { text } = caption;
    for (const phone of phones) text = text.replace(phonePattern(phone), HIDDEN_PHONE);
    return text === caption.text ? caption : { ...caption, text };
  });
  return hidden.some((caption, index) => caption !== captions[index]) ? hidden : captions;
}

/** Wspólna część obu wersji: przechowuje widok, odsłania karty i powiadamia ekran. */
export class ViewStore {
  #view: ConversationView = EMPTY_VIEW;
  #silence: ReturnType<typeof setTimeout> | undefined;
  #savedDetails: Details | null = null;
  readonly #phones = new Set<string>();
  readonly #listeners = new Set<() => void>();

  readonly getView = (): ConversationView => this.#view;

  readonly subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  /** Nowa rozmowa. Poprzednie karty zostają do pierwszego nowego wyniku. */
  protected reset(): void {
    this.#savedDetails = null;
    this.#phones.clear();
    const { cars } = this.#view;
    this.update({ ...EMPTY_VIEW, state: "connecting", cars, visibleCars: cars });
  }

  protected showCars(cars: readonly Car[]): void {
    const { captions, knownIds } = this.#view;
    const ids = new Set([...knownIds, ...cars.map(({ id }) => id)]);
    this.update({ cars, captionsBeforeCars: captions.length, knownIds: [...ids] });
  }

  protected update(change: Partial<ConversationView>): void {
    const view = { ...this.#view, ...change };
    const finished = FINISHED.includes(view.state);
    view.visibleCars = finished ? view.cars : findVisibleCars(view);
    if (view.details?.state === "saved") this.#savedDetails = view.details;
    if (view.details?.state === "to_confirm") {
      this.#phones.add(view.details.phone);
      // Po końcu rozmowy nie ma już kto tego zapisać.
      if (finished) view.details = this.#savedDetails;
    }
    // Numer był potrzebny tylko do sprawdzenia.
    if (finished || view.details?.state === "saved") {
      view.captions = hidePhones(view.captions, this.#phones);
    }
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
