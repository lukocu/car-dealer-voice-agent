import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { LiveKitConversation } from "./livekit.ts";
import { CAR } from "./testData.ts";

type Handler = (...values: never[]) => unknown;

const fake = vi.hoisted(() => ({ rooms: [] as unknown[], createMicrophone: vi.fn() }));

vi.mock("livekit-client", () => {
  class Room {
    events = new Map<string, Handler>();
    methods = new Map<string, Handler>();
    readCaption: Handler = () => {};
    remoteParticipants = new Map<string, object>();
    state = "Connected";
    canPlaybackAudio = true;
    startAudio = vi.fn(async () => {});
    connect = vi.fn(async () => {});
    disconnect = vi.fn(async () => {});
    localParticipant = {
      identity: "klient",
      publishTrack: vi.fn(async () => {}),
      performRpc: vi.fn(),
    };
    constructor() {
      fake.rooms.push(this);
    }
    on(name: string, handler: Handler) {
      this.events.set(name, handler);
      return this;
    }
    registerRpcMethod(name: string, handler: Handler) {
      this.methods.set(name, handler);
    }
    registerTextStreamHandler(_: string, handler: Handler) {
      this.readCaption = handler;
    }
  }
  return {
    Room,
    ConnectionState: new Proxy({}, { get: (_, name) => name }),
    RoomEvent: new Proxy({}, { get: (_, name) => name }),
    DefaultReconnectPolicy: class {},
    createLocalAudioTrack: fake.createMicrophone,
  };
});

const microphone = { stop: vi.fn(), mute: vi.fn(async () => {}), unmute: vi.fn(async () => {}) };
const session = { server_url: "wss://test", participant_token: "token" };

function lastRoom() {
  const room = fake.rooms.at(-1) as {
    events: Map<string, (...values: unknown[]) => void>;
    methods: Map<string, (data: { payload: string }) => Promise<string>>;
    readCaption: (reader: unknown, from: { identity: string }) => Promise<void>;
    remoteParticipants: Map<string, object>;
    state: string;
    canPlaybackAudio: boolean;
    startAudio: ReturnType<typeof vi.fn>;
    connect: ReturnType<typeof vi.fn>;
    disconnect: ReturnType<typeof vi.fn>;
    localParticipant: Record<"publishTrack" | "performRpc", ReturnType<typeof vi.fn>>;
  };
  return {
    ...room,
    setState: (state: string) => (room.state = state),
    allowAudio: (allowed: boolean) => {
      room.canPlaybackAudio = allowed;
      room.events.get("AudioPlaybackStatusChanged")?.();
    },
    emit: (name: string, ...values: unknown[]) => room.events.get(name)?.(...values),
    agentSays: (state: string) => {
      room.remoteParticipants.set("agent", {
        identity: "agent",
        isAgent: true,
        attributes: { "lk.agent.state": state },
      });
      room.events.get("ParticipantAttributesChanged")?.();
    },
    caption: (id: string, identity: string, ...chunks: string[]) =>
      room.readCaption(
        Object.assign(
          (async function* () {
            yield* chunks;
          })(),
          { info: { id: "strumień", attributes: { "lk.segment_id": id } } },
        ),
        { identity },
      ),
    showCars: (version: number, ...cars: object[]) =>
      room.methods.get("showCars")!({ payload: JSON.stringify({ version, cars }) }),
  };
}

async function connected() {
  const conversation = new LiveKitConversation();
  await conversation.start();
  const room = lastRoom();
  room.agentSays("listening");
  return { conversation, room, view: conversation.getView };
}

beforeEach(() => {
  vi.useFakeTimers();
  fake.rooms.length = 0;
  fake.createMicrophone.mockReset().mockResolvedValue(microphone);
  for (const method of Object.values(microphone)) method.mockClear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json(session)),
  );
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("łączy się i pokazuje, co robi agent", async () => {
  const conversation = new LiveKitConversation();
  expect(fetch).not.toHaveBeenCalled();
  await conversation.start();
  const room = lastRoom();

  expect(room.connect).toHaveBeenCalledWith("wss://test", "token");
  expect(room.localParticipant.publishTrack).toHaveBeenCalledWith(microphone);
  expect(conversation.getView().state).toBe("connecting");
  for (const state of ["listening", "thinking", "speaking"]) {
    room.agentSays(state);
    expect(conversation.getView().state).toBe(state);
  }
});

test("bez zgody na mikrofon nie prosi serwera o rozmowę", async () => {
  fake.createMicrophone.mockRejectedValue(new DOMException("", "NotAllowedError"));
  const conversation = new LiveKitConversation();
  await conversation.start();

  expect(conversation.getView()).toMatchObject({ state: "denied", microphoneFailed: false });
  expect(fetch).not.toHaveBeenCalled();
});

test.each(["NotFoundError", "NotReadableError"])(
  "niedziałający mikrofon (%s) ma własny opis, a nie błąd internetu",
  async (name) => {
    fake.createMicrophone.mockRejectedValue(new DOMException("", name));
    const conversation = new LiveKitConversation();
    await conversation.start();
    expect(conversation.getView()).toMatchObject({ state: "denied", microphoneFailed: true });

    fake.createMicrophone.mockResolvedValue(microphone);
    await conversation.start();
    expect(conversation.getView()).toMatchObject({ state: "connecting", microphoneFailed: false });
  },
);

test("mikrofon wyłączony w czasie łączenia nie wysyła dźwięku", async () => {
  let allow: (track: unknown) => void = () => {};
  fake.createMicrophone.mockReturnValue(new Promise((resolve) => (allow = resolve)));
  const conversation = new LiveKitConversation();
  const started = conversation.start();
  await conversation.toggleMute();
  expect(conversation.getView()).toMatchObject({ state: "connecting", muted: true });
  allow(microphone);
  await started;

  const [muted] = microphone.mute.mock.invocationCallOrder;
  const [published] = lastRoom().localParticipant.publishTrack.mock.invocationCallOrder;
  expect(muted).toBeLessThan(published!);
});

test("mikrofon wyłączony w czasie przerwy nie ukrywa łączenia", async () => {
  const { conversation, room, view } = await connected();
  room.emit("Reconnecting");
  await conversation.toggleMute();
  expect(microphone.mute).toHaveBeenCalled();
  expect(view()).toMatchObject({ state: "connecting", muted: true });
});

test("zablokowany dźwięk można włączyć", async () => {
  const { conversation, room, view } = await connected();
  room.allowAudio(false);
  expect(view().audioBlocked).toBe(true);
  await conversation.enableAudio();
  expect(room.startAudio).toHaveBeenCalled();
  room.allowAudio(true);
  expect(view().audioBlocked).toBe(false);
});

test("błąd serwera wyłącza mikrofon i pozwala spróbować ponownie", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 503 }));
  const conversation = new LiveKitConversation();
  await conversation.start();

  expect(conversation.getView().state).toBe("error");
  expect(microphone.stop).toHaveBeenCalled();
  await conversation.start();
  expect(conversation.getView().state).toBe("connecting");
});

test("kończy próbę, gdy agent nie dołączy w 15 s", async () => {
  const conversation = new LiveKitConversation();
  await conversation.start();
  vi.advanceTimersByTime(14_999);
  expect(conversation.getView().state).toBe("connecting");
  vi.advanceTimersByTime(1);

  expect(conversation.getView().state).toBe("error");
  expect(lastRoom().disconnect).toHaveBeenCalled();
});

test("rezygnacja w czasie pytania o mikrofon nie zaczyna rozmowy", async () => {
  let allow: (track: unknown) => void = () => {};
  fake.createMicrophone.mockReturnValue(new Promise((resolve) => (allow = resolve)));
  const conversation = new LiveKitConversation();
  const started = conversation.start();
  await conversation.end();
  allow(microphone);
  await started;

  expect(conversation.getView().state).toBe("ended");
  expect(microphone.stop).toHaveBeenCalled();
  expect(fetch).not.toHaveBeenCalled();
});

test("napisy tej samej wypowiedzi zastępują się, a mówiący się zgadza", async () => {
  const { room, view } = await connected();
  await room.caption("a", "agent", "Dzień ", "dobry");
  await room.caption("b", "klient", "Szukam");
  await room.caption("b", "klient", "Szukam SUV-a");

  expect(view().captions).toEqual([
    { id: "a", speaker: "agent", text: "Dzień dobry" },
    { id: "b", speaker: "client", text: "Szukam SUV-a" },
  ]);
});

test("pomija starsze karty i zgłasza złe dane", async () => {
  const { room, view } = await connected();
  await room.caption("a", "agent", "Dzień dobry");
  await room.showCars(2, CAR);
  await room.showCars(1);
  expect(view()).toMatchObject({ cars: [CAR], captionsBeforeCars: 1 });

  await expect(room.showCars(3, { ...CAR, price_pln: "x" })).rejects.toThrow();
  expect(view().cars).toEqual([CAR]);
});

test.each(["SignalReconnecting", "Reconnecting"])("po przerwie (%s) trwa ta sama rozmowa z aktualnymi kartami", async (lost) => {
  const { room, view } = await connected();
  await room.showCars(1, CAR);
  await room.caption("a", "agent", "Dzień dobry");
  const newer = { ...CAR, id: 2 };
  room.localParticipant.performRpc.mockResolvedValue(JSON.stringify({ version: 2, cars: [newer] }));

  room.emit(lost);
  expect(view().state).toBe("connecting");
  room.emit("Reconnected");
  await vi.waitFor(() => expect(view().cars).toEqual([newer]));

  expect(view().state).toBe("listening");
  expect(view().captions).toHaveLength(1);
  expect(fake.rooms).toHaveLength(1);
});

test("wyłączony mikrofon widać, gdy agent słucha", async () => {
  const { conversation, room, view } = await connected();
  await conversation.toggleMute();
  expect(microphone.mute).toHaveBeenCalledOnce();
  expect(view()).toMatchObject({ state: "muted", muted: true });
  room.agentSays("speaking");
  expect(view()).toMatchObject({ state: "speaking", muted: true });
  room.agentSays("listening");
  await conversation.toggleMute();
  expect(microphone.unmute).toHaveBeenCalledOnce();
  expect(view()).toMatchObject({ state: "listening", muted: false });
});

test("koniec rozmowy to nie błąd", async () => {
  const first = await connected();
  await first.conversation.end();
  first.room.emit("Disconnected");
  expect(first.view().state).toBe("ended");
  expect(first.room.disconnect).toHaveBeenCalled();
});

test("pełne łączenie od nowa zgłasza zniknięcie agenta, ale nie kończy rozmowy", async () => {
  const { room, view } = await connected();
  room.localParticipant.performRpc.mockResolvedValue(JSON.stringify({ version: 1, cars: [CAR] }));
  room.remoteParticipants.clear();
  room.emit("ParticipantDisconnected", { isAgent: true });
  room.setState("Reconnecting");
  room.emit("Reconnecting");
  // Kolejna nieudana próba w tej samej przerwie.
  room.emit("ParticipantDisconnected", { isAgent: true });
  vi.advanceTimersByTime(40_000);
  expect(view().state).toBe("connecting");
  room.agentSays("listening");
  room.setState("Connected");
  room.emit("Reconnected");
  await vi.waitFor(() => expect(view().cars).toEqual([CAR]));
  vi.advanceTimersByTime(40_000);

  expect(view().state).toBe("listening");
  expect(room.disconnect).not.toHaveBeenCalled();
});

test("agent, który wraca, dosyła karty, a brak powrotu w 15 s to błąd", async () => {
  const { room, view } = await connected();
  await room.caption("a", "agent", "Dzień dobry");
  room.localParticipant.performRpc.mockResolvedValue(JSON.stringify({ version: 1, cars: [CAR] }));
  room.emit("ParticipantDisconnected", { isAgent: true });
  expect(view().state).toBe("connecting");
  room.emit("ParticipantConnected");
  await vi.waitFor(() => expect(view()).toMatchObject({ state: "listening", cars: [CAR] }));

  room.remoteParticipants.clear();
  room.emit("ParticipantDisconnected", { isAgent: true });
  vi.advanceTimersByTime(15_000);
  expect(view().state).toBe("error");
});

test("nowa rozmowa zostawia karty, czyści napisy i liczy wersje od nowa", async () => {
  const { conversation, room, view } = await connected();
  await room.showCars(5, CAR);
  await room.caption("a", "agent", "Dzień dobry");
  await conversation.end();
  await conversation.start();
  expect(view()).toMatchObject({ captions: [], cars: [CAR] });

  const newer = { ...CAR, id: 2 };
  await room.showCars(6, CAR);
  await lastRoom().showCars(1, newer);
  expect(view().cars).toEqual([newer]);
});
