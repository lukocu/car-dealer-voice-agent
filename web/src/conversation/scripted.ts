import { type Access, AccessStore, type AccessView } from "./access.ts";
import { type Car, type Conversation, type ConversationView, ViewStore } from "./conversation.ts";

/** Wejście do testów: bez serwera i adresu. */
export class ScriptedAccess extends AccessStore implements Access {
  checks = 0;

  constructor(view: Partial<AccessView> = {}) {
    super();
    this.show({ state: "active", remaining: 5, ...view });
  }

  show(change: Partial<AccessView>): void {
    this.update(change);
  }

  readonly check = async (): Promise<void> => void this.checks++;
}

/** Rozmowa do testów: bez sieci i mikrofonu. Test sam wybiera, co widać. */
export class ScriptedConversation extends ViewStore implements Conversation {
  /** Auta, dla których naciśnięto „Umów jazdę”. */
  readonly booked: number[] = [];

  constructor(view: Partial<ConversationView> = {}) {
    super();
    this.show(view);
  }

  /** Podane auta są na ekranie od razu i pochodzą z tej rozmowy. */
  show(change: Partial<ConversationView>): void {
    const { cars } = change;
    this.update(cars ? { visibleCars: cars, knownIds: cars.map(({ id }) => id), ...change } : change);
  }

  /** Agent znalazł auta, ale jeszcze o nich nie mówi. */
  find(cars: readonly Car[]): void {
    this.showCars(cars);
  }

  readonly start = async (): Promise<void> => this.reset();

  readonly end = async (): Promise<void> => this.update({ state: "ended", muted: false });

  readonly toggleMute = async (): Promise<void> => {
    const { state, muted } = this.getView();
    this.update({ muted: !muted });
    if (state === "listening" || state === "muted") this.update({ state: muted ? "listening" : "muted" });
  };

  readonly bookDrive = async (carId: number): Promise<void> => void this.booked.push(carId);

  readonly enableAudio = async (): Promise<void> => this.update({ audioBlocked: false });
}
