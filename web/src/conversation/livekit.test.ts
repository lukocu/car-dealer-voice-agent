import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { AccessRefused } from "./access.ts";
import { SILENCE_MS } from "./conversation.ts";
import { LiveKitConversation } from "./livekit.ts";
import { CAR, DRIVE } from "./testData.ts";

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
const session = { url: "wss://test", token: "token" };
const requestSession = vi.fn(async () => session);

const NO_DETAILS = { version: 0, details: null };
const { phone: _, ...details } = DRIVE;
const SAVED = { ...details, state: "saved" };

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
    showList: (version: number, cars: object[], others: object[]) =>
      room.methods.get("showCars")!({ payload: JSON.stringify({ version, cars, others }) }),
    showDetails: (version: number, details: object | null) =>
      room.methods.get("showDetails")!({ payload: JSON.stringify({ version, details }) }),
    endConversation: (payload: string) => room.methods.get("endConversation")!({ payload }),
    answers: (answers: Record<string, object>) =>
      room.localParticipant.performRpc.mockImplementation(async ({ method }) =>
        JSON.stringify(answers[method] ?? NO_DETAILS),
      ),
  };
}

async function connected() {
  const conversation = new LiveKitConversation(requestSession);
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
  requestSession.mockClear();
});

afterEach(() => {
  vi.useRealTimers();
});

test("łączy się i pokazuje, co robi agent", async () => {
  const conversation = new LiveKitConversation(requestSession);
  expect(requestSession).not.toHaveBeenCalled();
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
  const conversation = new LiveKitConversation(requestSession);
  await conversation.start();

  expect(conversation.getView()).toMatchObject({ state: "denied", microphoneFailed: false });
  expect(requestSession).not.toHaveBeenCalled();
});

test.each(["NotFoundError", "NotReadableError"])(
  "niedziałający mikrofon (%s) ma własny opis, a nie błąd internetu",
  async (name) => {
    fake.createMicrophone.mockRejectedValue(new DOMException("", name));
    const conversation = new LiveKitConversation(requestSession);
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
  const conversation = new LiveKitConversation(requestSession);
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
  requestSession.mockRejectedValueOnce(new Error("Serwer odpowiedział kodem 503"));
  const conversation = new LiveKitConversation(requestSession);
  await conversation.start();

  expect(conversation.getView().state).toBe("error");
  expect(microphone.stop).toHaveBeenCalled();
  await conversation.start();
  expect(conversation.getView().state).toBe("connecting");
});

test("odmowa wejścia wyłącza mikrofon i wraca na start bez łączenia", async () => {
  requestSession.mockRejectedValueOnce(new AccessRefused());
  const conversation = new LiveKitConversation(requestSession);
  await conversation.start();

  expect(conversation.getView().state).toBe("start");
  expect(microphone.stop).toHaveBeenCalled();
  expect(lastRoom().connect).not.toHaveBeenCalled();
});

test("kończy próbę, gdy agent nie dołączy w 15 s", async () => {
  const conversation = new LiveKitConversation(requestSession);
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
  const conversation = new LiveKitConversation(requestSession);
  const started = conversation.start();
  await conversation.end();
  allow(microphone);
  await started;

  expect(conversation.getView().state).toBe("ended");
  expect(microphone.stop).toHaveBeenCalled();
  expect(requestSession).not.toHaveBeenCalled();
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
  room.answers({ getCurrentCars: { version: 2, cars: [newer] } });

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

test("koniec z powodu limitu czasu to nie awaria, a nowa rozmowa o nim zapomina", async () => {
  const { conversation, room, view } = await connected();
  await room.showDetails(1, DRIVE);
  expect(await room.endConversation('{"reason":"time_limit"}')).toBe("ok");
  room.emit("Disconnected");
  // Niepotwierdzona jazda znika, bo nikt jej już nie zapisze.
  expect(view()).toMatchObject({ state: "ended", endReason: "time_limit", details: null });
  expect(room.disconnect).toHaveBeenCalled();

  await conversation.start();
  expect(view().endReason).toBeNull();
  // Spóźniona wiadomość ze starego pokoju.
  await room.endConversation('{"reason":"time_limit"}');
  expect(view().state).toBe("connecting");
});

test.each(["", "null", "{}", '{"reason":"inny"}'])("nieznany powód końca (%s) jest odrzucany", async (payload) => {
  const { room, view } = await connected();
  await expect(room.endConversation(payload)).rejects.toThrow();
  expect(view().state).toBe("listening");
  room.emit("Disconnected");
  expect(view()).toMatchObject({ state: "error", endReason: null });
});

test("pełne łączenie od nowa zgłasza zniknięcie agenta, ale nie kończy rozmowy", async () => {
  const { room, view } = await connected();
  room.answers({ getCurrentCars: { version: 1, cars: [CAR] } });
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
  room.answers({ getCurrentCars: { version: 1, cars: [CAR] } });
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

test("jazda na ekranie idzie za agentem, a starsza i błędna jej nie zmienia", async () => {
  const { room, view } = await connected();
  await room.showDetails(2, DRIVE);
  await room.showDetails(1, null);
  await expect(room.showDetails(3, { ...DRIVE, phone: "601" })).rejects.toThrow();
  expect(view().details).toEqual(DRIVE);
  await room.showDetails(3, SAVED);
  expect(view().details).toEqual(SAVED);
});

test("po przerwie wraca aktualna jazda, nawet gdy karty się nie odświeżą", async () => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  const { room, view } = await connected();
  await room.showDetails(1, DRIVE);
  room.answers({ getCurrentCars: {}, getCurrentDetails: { version: 2, details: SAVED } });
  room.emit("Reconnecting");
  room.emit("Reconnected");
  await vi.waitFor(() => expect(view().details).toEqual(SAVED));
  await vi.waitFor(() => expect(warn).toHaveBeenCalledOnce());

  room.answers({ getCurrentCars: { version: 1, cars: [] }, getCurrentDetails: { version: 1, details: DRIVE } });
  room.emit("Reconnected");
  await vi.waitFor(() => expect(room.localParticipant.performRpc).toHaveBeenCalledTimes(4));
  expect(view().details).toEqual(SAVED);
  warn.mockRestore();
});

test("numer telefonu znika z ekranu po zapisie i po końcu rozmowy", async () => {
  const shown = (view: object) => JSON.stringify(view).replace(/[\s,.-]/g, "");
  const summary = "Anna, 601 234 045. Czy wszystko się zgadza?";
  const first = await connected();
  await first.room.showDetails(1, DRIVE);
  await first.room.caption("a", "agent", summary);
  expect(shown(first.view())).toContain("601234045");
  await first.room.showDetails(2, SAVED);
  await first.room.caption("b", "klient", "601. 234, 045");
  expect(shown(first.view())).not.toContain("601234045");
  expect(first.view().captions[0]?.text).toBe("Anna, ••• ••• •••. Czy wszystko się zgadza?");

  // Koniec w czasie zmiany danych zostawia tylko jazdę, która jest zapisana.
  await first.room.showDetails(3, DRIVE);
  await first.conversation.end();
  expect(first.view().details).toEqual(SAVED);
  await first.conversation.start();
  expect(first.view().details).toBeNull();

  const second = await connected();
  await second.room.showDetails(1, DRIVE);
  await second.room.caption("a", "agent", summary);
  second.room.emit("Disconnected");
  expect(second.view().details).toBeNull();
  expect(shown(second.view())).not.toContain("601234045");
});

test.each([
  ["Umów jazdę", "bookDrive", "bookDrive"],
  ["Zapytaj", "askAbout", "askCar"],
] as const)("„%s” wysyła agentowi numer auta, ale nie w czasie łączenia ani po końcu", async (_, press, method) => {
  const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
  const { conversation, room, view } = await connected();
  const { performRpc } = room.localParticipant;
  await conversation[press](7);
  expect(performRpc).toHaveBeenCalledExactlyOnceWith({
    destinationIdentity: "agent",
    method,
    payload: JSON.stringify({ car_id: 7 }),
  });
  performRpc.mockRejectedValueOnce(new Error("agent nie zna auta"));
  await conversation[press](8);
  expect(warn).toHaveBeenCalledOnce();
  expect(view().state).toBe("listening");

  room.emit("Reconnecting");
  await conversation[press](7);
  await conversation.end();
  await conversation[press](7);
  expect(performRpc).toHaveBeenCalledTimes(2);
  warn.mockRestore();
});

test("auta z poprzedniej rozmowy nie są znane agentowi", async () => {
  const { conversation, room, view } = await connected();
  await room.showCars(1, CAR);
  await room.showCars(2, { ...CAR, id: 2 });
  expect(view().knownIds).toEqual([CAR.id, 2]);
  await conversation.end();
  await conversation.start();
  expect(view().knownIds).toEqual([]);
});

const [JUKE, MICRA, LEAF] = ["Juke", "Micra", "Leaf"].map((model, index) => ({ ...CAR, id: index + 2, model }));
const ids = (cars: readonly { id: number }[]) => cars.map(({ id }) => id);

test("lista czeka na ostatnią nową kartę, także odsłoniętą po ciszy", async () => {
  const { room, view } = await connected();
  const onScreen = () => [ids(view().visibleCars), ids(view().visibleOthers)];
  await room.showList(1, [CAR, JUKE!], [MICRA!]);
  room.agentSays("speaking");
  await room.caption("a", "agent", "Nissan Qashqai kosztuje 52 000 zł.");
  expect(onScreen()).toEqual([[1], []]);
  await room.caption("b", "agent", "Nissan Juke też jest wolny.");
  expect(onScreen()).toEqual([[1, 2], [3]]);

  // Nowy wynik w trakcie mówienia. Micra dostała kartę, więc schodzi ze starej listy od razu.
  await room.showList(2, [MICRA!, LEAF!], [CAR]);
  expect(onScreen()).toEqual([[1, 2], [3]]);
  await room.caption("c", "agent", "Nissan Micra");
  expect(onScreen()).toEqual([[3], []]);
  room.agentSays("listening");
  vi.advanceTimersByTime(SILENCE_MS);
  expect(onScreen()).toEqual([[3, 4], [1]]);
});

test("auto z listy dostaje kartę, a pozostałe karty nie znikają nawet na chwilę", async () => {
  const { room, view } = await connected();
  const onScreen = () => [ids(view().visibleCars), ids(view().visibleOthers)];
  await room.showList(1, [CAR], [JUKE!, MICRA!]);
  await room.caption("a", "agent", "Nissan Qashqai kosztuje 52 000 zł.");
  await room.showList(2, [CAR, JUKE!], [MICRA!]);
  expect(onScreen()).toEqual([[1], [2, 3]]);
  await room.caption("b", "agent", "Nissan Juke kosztuje 52 000 zł.");
  expect(onScreen()).toEqual([[1, 2], [3]]);

  // Następne auto zastępuje poprzednie dodane, a tamto wraca na listę.
  await room.showList(3, [CAR, MICRA!], [JUKE!]);
  expect(onScreen()).toEqual([[1, 2], [3]]);
  await room.caption("c", "agent", "Nissan Micra kosztuje 52 000 zł.");
  expect(onScreen()).toEqual([[1, 3], [2]]);

  // Sprzedane auto znika z listy, a napisy dalej wskazują obecną kartę.
  const { captionsBeforeCars } = view();
  await room.showList(4, [CAR, MICRA!], []);
  expect(onScreen()).toEqual([[1, 3], []]);
  expect(view().captionsBeforeCars).toBe(captionsBeforeCars);
});

test("po przerwie wraca aktualna lista, a po końcu rozmowy zostaje bez znanych aut", async () => {
  const { conversation, room, view } = await connected();
  await room.showList(1, [CAR], [JUKE!]);
  await room.caption("a", "agent", "Nissan Qashqai");
  room.answers({ getCurrentCars: { version: 2, cars: [CAR], others: [MICRA] } });
  room.emit("Reconnecting");
  expect(ids(view().visibleOthers)).toEqual([2]);
  room.emit("Reconnected");
  await vi.waitFor(() => expect(ids(view().visibleOthers)).toEqual([3]));
  // Klient mógł nacisnąć auto z poprzedniej listy, więc agent i strona nadal je znają.
  expect(view().knownIds).toEqual([1, 2, 3]);

  await conversation.end();
  expect(ids(view().visibleOthers)).toEqual([3]);
  await conversation.start();
  expect(ids(view().visibleOthers)).toEqual([3]);
  expect(view().knownIds).toEqual([]);
});
