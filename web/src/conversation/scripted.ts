import {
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

  show(change: Partial<ConversationView>): void {
    this.update(change);
  }

  readonly start = async (): Promise<void> => this.update({ ...EMPTY_VIEW, state: "connecting" });

  readonly end = async (): Promise<void> => this.update({ state: "ended", muted: false });

  readonly toggleMute = async (): Promise<void> => {
    const muted = !this.getView().muted;
    this.update({ muted, state: muted ? "muted" : "listening" });
  };
}
