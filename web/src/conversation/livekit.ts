import {
  ConnectionState,
  createLocalAudioTrack,
  DefaultReconnectPolicy,
  type LocalAudioTrack,
  type Participant,
  type RemoteTrack,
  Room,
  RoomEvent,
  type TextStreamReader,
} from "livekit-client";
import { parseCars } from "./cars.ts";
import {
  type Conversation,
  type ConversationState,
  EMPTY_VIEW,
  ViewStore,
  withCaption,
} from "./conversation.ts";

// Tyle strona czeka na agenta na początku i gdy zniknie z pokoju.
const AGENT_JOIN_LIMIT_MS = 15_000;
// Próby powrotu trwają około 60 s, tyle samo czeka agent.
const RECONNECT_DELAYS_MS = [0, 300, 1200, 2700, 4800, ...Array<number>(8).fill(7000)];
const AGENT_STATE = "lk.agent.state";
const SEGMENT_ID = "lk.segment_id";
const AGENT_STATES: Record<string, ConversationState> = {
  listening: "listening",
  thinking: "thinking",
  speaking: "speaking",
};

async function requestSession(): Promise<{ url: string; token: string }> {
  const response = await fetch("/api/session", { method: "POST" });
  if (!response.ok) throw new Error(`Serwer odpowiedział kodem ${response.status}`);
  const { server_url: url, participant_token: token } = await response.json();
  if (typeof url !== "string" || typeof token !== "string") throw new Error("Zła odpowiedź serwera");
  return { url, token };
}

const REFUSED = "NotAllowedError";
// Nie ma mikrofonu albo używa go inny program.
const FAILED = ["NotFoundError", "NotReadableError"];

const errorName = (error: unknown) =>
  typeof error === "object" && error !== null && "name" in error ? String(error.name) : "";

/** Każda rozmowa ma nowy pokój. Zdarzenia ze starego pokoju są pomijane. */
export class LiveKitConversation extends ViewStore implements Conversation {
  #room: Room | null = null;
  #microphone: LocalAudioTrack | null = null;
  #carsVersion = 0;
  #agentTimer: number | undefined;

  readonly start = async (): Promise<void> => {
    if (this.#room) return;
    const room = this.#createRoom();
    this.#room = room;
    this.#carsVersion = 0;
    // Poprzednie karty zostają do pierwszego nowego wyniku.
    const { cars } = this.getView();
    this.update({ ...EMPTY_VIEW, state: "connecting", cars, visibleCars: cars });

    let microphone: LocalAudioTrack | undefined;
    try {
      // Najpierw mikrofon: bez zgody rozmowa się nie zaczyna i nic nie kosztuje.
      microphone = await createLocalAudioTrack({
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      });
      if (this.#room !== room) return microphone.stop();
      const { url, token } = await requestSession();
      if (this.#room !== room) return microphone.stop();
      this.#waitForAgent(room);
      await room.connect(url, token);
      if (this.#room !== room) {
        microphone.stop();
        return await room.disconnect();
      }
      this.#microphone = microphone;
      // Mikrofon wyłączony w czasie łączenia nie wysyła ani chwili dźwięku.
      if (this.getView().muted) await microphone.mute();
      await room.localParticipant.publishTrack(microphone);
      this.#showAgentState(room);
    } catch (error) {
      microphone?.stop();
      const microphoneFailed = FAILED.includes(errorName(error));
      const denied = microphoneFailed || errorName(error) === REFUSED;
      this.#finish(room, denied ? "denied" : "error", microphoneFailed);
    }
  };

  readonly end = async (): Promise<void> => {
    if (this.#room) this.#finish(this.#room, "ended");
  };

  readonly toggleMute = async (): Promise<void> => {
    const room = this.#room;
    if (!room) return;
    const muted = !this.getView().muted;
    await (muted ? this.#microphone?.mute() : this.#microphone?.unmute());
    if (this.#room !== room) return;
    this.update({ muted });
    // W czasie łączenia ostatni znany stan agenta może być nieaktualny.
    if (this.getView().state !== "connecting") this.#showAgentState(room);
  };

  readonly enableAudio = async (): Promise<void> => {
    try {
      await this.#room?.startAudio();
    } catch (error) {
      console.warn("Nie udało się włączyć dźwięku", error);
    }
  };

  #createRoom(): Room {
    const room = new Room({ reconnectPolicy: new DefaultReconnectPolicy(RECONNECT_DELAYS_MS) });
    room.registerTextStreamHandler("lk.transcription", (reader, { identity }) =>
      this.#readCaption(room, reader, identity),
    );
    room.registerRpcMethod("showCars", async ({ payload }) => {
      if (!this.#showCars(room, payload)) throw new Error("Nieprawidłowe dane aut");
      return "ok";
    });
    room
      .on(RoomEvent.TrackSubscribed, (track: RemoteTrack) => {
        document.body.append(track.attach());
      })
      .on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack) => {
        for (const element of track.detach()) element.remove();
      })
      .on(RoomEvent.AudioPlaybackStatusChanged, () => {
        if (this.#room === room) this.update({ audioBlocked: !room.canPlaybackAudio });
      })
      .on(RoomEvent.ParticipantConnected, () => {
        this.#showAgentState(room);
        // Agent wrócił w trakcie rozmowy, więc jego ostatnie karty mogły nie dojść.
        if (this.getView().captions.length) void this.#refreshCars(room);
      })
      .on(RoomEvent.ParticipantAttributesChanged, () => this.#showAgentState(room))
      .on(RoomEvent.ParticipantDisconnected, (participant: Participant) => {
        // Biblioteka zgłasza to też przy własnym pełnym łączeniu. Wtedy to ona liczy czas.
        if (participant.isAgent && room.state === ConnectionState.Connected) this.#waitForAgent(room);
      })
      .on(RoomEvent.SignalReconnecting, () => this.#showReconnecting(room))
      .on(RoomEvent.Reconnecting, () => this.#showReconnecting(room))
      .on(RoomEvent.Reconnected, () => {
        this.#waitForAgent(room);
        this.#showAgentState(room);
        void this.#refreshCars(room);
      })
      .on(RoomEvent.Disconnected, () => this.#finish(room, "error"));
    return room;
  }

  #agent(room: Room): Participant | undefined {
    return [...room.remoteParticipants.values()].find((participant) => participant.isAgent);
  }

  #showAgentState(room: Room): void {
    if (this.#room !== room) return;
    const state = AGENT_STATES[this.#agent(room)?.attributes[AGENT_STATE] ?? ""];
    // Agent jeszcze się przygotowuje, więc zostaje „Łączę”.
    if (!state) return;
    window.clearTimeout(this.#agentTimer);
    this.update({ state: state === "listening" && this.getView().muted ? "muted" : state });
  }

  /** Krótka utrata samego połączenia sterującego też jest przerwą. Jej czas ogranicza biblioteka. */
  #showReconnecting(room: Room): void {
    if (this.#room !== room) return;
    window.clearTimeout(this.#agentTimer);
    this.update({ state: "connecting" });
  }

  #waitForAgent(room: Room): void {
    if (this.#room !== room) return;
    window.clearTimeout(this.#agentTimer);
    this.#agentTimer = window.setTimeout(() => this.#finish(room, "error"), AGENT_JOIN_LIMIT_MS);
    this.update({ state: "connecting" });
  }

  async #readCaption(room: Room, reader: TextStreamReader, identity: string): Promise<void> {
    const id = reader.info.attributes?.[SEGMENT_ID] ?? reader.info.id;
    const speaker = identity === room.localParticipant.identity ? "client" : "agent";
    let text = "";
    for await (const chunk of reader) {
      text += chunk;
      if (this.#room !== room) return;
      this.update({ captions: withCaption(this.getView().captions, { id, speaker, text }) });
    }
  }

  #showCars(room: Room, payload: string): boolean {
    const message = parseCars(payload);
    if (!message) return false;
    if (this.#room === room && message.version > this.#carsVersion) {
      this.#carsVersion = message.version;
      this.update({ cars: message.cars, captionsBeforeCars: this.getView().captions.length });
    }
    return true;
  }

  /** Karty wysłane w czasie przerwy w internecie nie doszły, więc strona o nie pyta. */
  async #refreshCars(room: Room): Promise<void> {
    const agent = this.#agent(room);
    if (!agent) return;
    try {
      const destinationIdentity = agent.identity;
      const method = "getCurrentCars";
      this.#showCars(
        room,
        await room.localParticipant.performRpc({ destinationIdentity, method, payload: "" }),
      );
    } catch (error) {
      console.warn("Nie udało się odświeżyć kart", error);
    }
  }

  /** Pierwszy powód końca wygrywa. */
  #finish(room: Room, state: "ended" | "error" | "denied", microphoneFailed = false): void {
    if (this.#room !== room) return;
    this.#room = null;
    this.#microphone = null;
    window.clearTimeout(this.#agentTimer);
    this.update({ state, microphoneFailed, muted: false, audioBlocked: false });
    void room.disconnect();
  }
}
