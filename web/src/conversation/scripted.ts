import {
  type Car,
  type Conversation,
  type ConversationView,
  EMPTY_VIEW,
  ViewStore,
} from "./conversation.ts";

/** Rozmowa do testów: bez sieci i mikrofonu. Test sam wybiera, co widać. */
export class ScriptedConversation extends ViewStore implements Conversation {
  constructor(view: Partial<ConversationView> = {}) {
    super();
    this.show(view);
  }

  /** Podane auta są na ekranie od razu. */
  show(change: Partial<ConversationView>): void {
    this.update(change.cars ? { visibleCars: change.cars, ...change } : change);
  }

  /** Agent znalazł auta, ale jeszcze o nich nie mówi. */
  find(cars: readonly Car[]): void {
    this.update({ cars, captionsBeforeCars: this.getView().captions.length });
  }

  readonly start = async (): Promise<void> => {
    const { cars } = this.getView();
    this.update({ ...EMPTY_VIEW, state: "connecting", cars, visibleCars: cars });
  };

  readonly end = async (): Promise<void> => this.update({ state: "ended", muted: false });

  readonly toggleMute = async (): Promise<void> => {
    const { state, muted } = this.getView();
    this.update({ muted: !muted });
    if (state === "listening" || state === "muted") this.update({ state: muted ? "listening" : "muted" });
  };

  readonly enableAudio = async (): Promise<void> => this.update({ audioBlocked: false });
}
