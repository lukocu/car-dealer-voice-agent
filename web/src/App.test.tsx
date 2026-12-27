import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App.tsx";
import type { AccessState, AccessView } from "./conversation/access.ts";
import { type ConversationState, SILENCE_MS } from "./conversation/conversation.ts";
import { ScriptedAccess, ScriptedConversation } from "./conversation/scripted.ts";
import { CAR, CONTACT, DRIVE } from "./conversation/testData.ts";

afterEach(cleanup);

const button = (name: string) => screen.getByRole("button", { name });

test.each<[ConversationState, string, string]>([
  ["start", "Gotowy do rozmowy", "Zacznij rozmowę"],
  ["connecting", "Łączę", "Zakończ"],
  ["listening", "Słucham", "Mikrofon"],
  ["muted", "Mikrofon wyłączony", "Mikrofon"],
  ["thinking", "Sprawdzam auta", "Mikrofon"],
  ["speaking", "Mówię", "Mikrofon"],
  ["denied", "Brak zgody na mikrofon. Bez mikrofonu asystent Cię nie usłyszy. Zezwól na niego w ustawieniach strony, obok jej adresu.", "Spróbuj ponownie"],
  ["error", "Połączenie przerwane. Sprawdź internet i połącz się ponownie.", "Połącz ponownie"],
  ["ended", "Rozmowa zakończona. Dziękujemy za rozmowę. Z tego linku zostało 5 rozmów.", "Zacznij nową rozmowę"],
])("stan %s ma swój tekst i przycisk", (state, announcement, name) => {
  render(<App conversation={new ScriptedConversation({ state, muted: state === "muted" })} access={new ScriptedAccess()} />);

  expect(screen.getByRole("status").textContent).toBe(announcement);
  expect(button(name)).toBeTruthy();
  expect(screen.getByText("Rozmawiasz z asystentem AI")).toBeTruthy();
});

test("niedziałający mikrofon ma własny opis", () => {
  render(<App conversation={new ScriptedConversation({ state: "denied", microphoneFailed: true })} access={new ScriptedAccess()} />);
  expect(screen.getByRole("heading", { name: "Mikrofon nie działa" })).toBeTruthy();
  expect(button("Spróbuj ponownie")).toBeTruthy();
});

test("przycisk mikrofonu pokazuje wyłączenie także wtedy, gdy agent mówi", () => {
  render(<App conversation={new ScriptedConversation({ state: "speaking", muted: true })} access={new ScriptedAccess()} />);
  expect(button("Mikrofon").getAttribute("aria-pressed")).toBe("false");
});

test("zablokowany dźwięk ma przycisk, który znika po włączeniu", async () => {
  render(<App conversation={new ScriptedConversation({ state: "speaking", audioBlocked: true })} access={new ScriptedAccess()} />);
  expect(screen.getByRole("status").textContent).toContain("Przeglądarka zablokowała dźwięk.");
  await act(async () => void fireEvent.click(button("Włącz dźwięk")));
  expect(screen.queryByRole("button", { name: "Włącz dźwięk" })).toBeNull();
});

test("karta pokazuje dane auta, a „Teraz omawiane” idzie za głosem", () => {
  const conversation = new ScriptedConversation({ state: "speaking" });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  const card = (name: string) => screen.getByRole("article", { name });
  act(() => conversation.show({ cars: [CAR, { ...CAR, id: 2, model: "Juke", photo: null }] }));

  expect(card("Nissan Qashqai").textContent?.replace(/\s/g, " ")).toContain(
    "Nissan Qashqai2015 · 70 403 km · białybenzyna · 115 KM · manualna52 000 zł",
  );
  expect(card("Nissan Juke").textContent).toContain("Brak zdjęcia");
  expect(screen.queryByText("Teraz omawiane")).toBeNull();

  const say = (text: string) =>
    act(() => conversation.show({ captions: [{ id: "a", speaker: "agent", text }] }));
  say("Nissan Qashqai kosztuje 52 000 zł.");
  expect(card("Nissan Qashqai").getAttribute("aria-current")).toBe("true");
  say("Nissan Qashqai kosztuje 52 000 zł. Nissan Juke");
  expect(card("Nissan Juke").textContent).toContain("Teraz omawiane");
  expect(screen.getAllByText("Teraz omawiane")).toHaveLength(1);

  act(() => conversation.show({ state: "ended" }));
  expect(screen.queryByText("Teraz omawiane")).toBeNull();
  expect(screen.getAllByRole("article")).toHaveLength(2);
});

test("zdjęcie, które się nie wczyta, wygląda jak brak zdjęcia", () => {
  render(<App conversation={new ScriptedConversation({ state: "listening", cars: [CAR] })} access={new ScriptedAccess()} />);
  expect(screen.getByText("Wczytuję auto")).toBeTruthy();
  fireEvent.load(screen.getByAltText("Nissan Qashqai, zdjęcie poglądowe"));
  expect(screen.getByText("zdjęcie poglądowe")).toBeTruthy();
  expect(screen.queryByText("Wczytuję auto")).toBeNull();

  fireEvent.error(screen.getByRole("img"));
  expect(screen.getByText("Brak zdjęcia")).toBeTruthy();
  expect(screen.queryByText("Jan Testowy")).toBeNull();
});

test("przyciski prowadzą przez rozmowę, a karty zostają", async () => {
  const conversation = new ScriptedConversation();
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  const press = async (name: string) => act(async () => void fireEvent.click(button(name)));

  await press("Zacznij rozmowę");
  act(() => conversation.show({ state: "listening", cars: [CAR] }));
  await press("Mikrofon");
  expect(screen.getByRole("status").textContent).toBe("Mikrofon wyłączony");
  await press("Zakończ");
  await press("Zacznij nową rozmowę");
  expect(screen.getByRole("status").textContent).toBe("Łączę");
  expect(screen.getAllByRole("article")).toHaveLength(1);
});

test("karta pojawia się dopiero, gdy agent mówi o aucie, a reszta po chwili ciszy", () => {
  vi.useFakeTimers();
  try {
    const conversation = new ScriptedConversation({ state: "thinking" });
    render(<App conversation={conversation} access={new ScriptedAccess()} />);
    const names = () => screen.queryAllByRole("article").map((card) => card.getAttribute("aria-label"));
    const wait = (time: number) => act(() => vi.advanceTimersByTime(time));
    const [juke, micra] = [{ ...CAR, id: 2, model: "Juke" }, { ...CAR, id: 3, model: "Micra" }];
    act(() => conversation.find([CAR, juke, micra]));
    expect(names()).toEqual([]);

    const say = (text: string) =>
      act(() => conversation.show({ state: "speaking", captions: [{ id: "a", speaker: "agent", text }] }));
    say("Nissan");
    expect(names()).toEqual([]);
    say("Nissan Qashqai kosztuje 52 000 zł.");
    expect(names()).toEqual(["Nissan Qashqai"]);
    say("Nissan Qashqai kosztuje 52 000 zł. Nissan Juke");
    expect(names()).toEqual(["Nissan Qashqai", "Nissan Juke"]);

    // Krótka przerwa między zdaniami niczego nie odsłania.
    act(() => conversation.show({ state: "listening" }));
    wait(SILENCE_MS - 1);
    act(() => conversation.show({ state: "speaking" }));
    wait(SILENCE_MS);
    expect(names()).toHaveLength(2);
    act(() => conversation.show({ state: "listening" }));
    wait(SILENCE_MS);
    expect(names()).toEqual(["Nissan Qashqai", "Nissan Juke", "Nissan Micra"]);

    // Poprzednie karty czekają na pierwsze nowe auto, a koniec rozmowy odsłania wszystkie.
    act(() => conversation.show({ state: "thinking" }));
    act(() => conversation.find([{ ...CAR, id: 4, model: "Leaf" }, { ...CAR, id: 5, model: "Note" }]));
    expect(names()).toHaveLength(3);
    act(() => conversation.show({ state: "ended" }));
    expect(names()).toEqual(["Nissan Leaf", "Nissan Note"]);
  } finally {
    vi.useRealTimers();
  }
});

test("„Umów jazdę” podaje numer auta i działa tylko w trwającej rozmowie", () => {
  const conversation = new ScriptedConversation({
    state: "speaking",
    cars: [CAR, { ...CAR, id: 2, model: "Juke" }],
  });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  const book = () => screen.queryByRole("button", { name: "Umów jazdę: Nissan Juke" });
  const setState = (state: ConversationState) => act(() => conversation.show({ state }));
  fireEvent.click(book()!);
  expect(conversation.booked).toEqual([2]);

  setState("connecting");
  expect(book()?.getAttribute("aria-disabled")).toBe("true");
  fireEvent.click(book()!);
  expect(conversation.booked).toEqual([2]);
  for (const state of ["start", "denied", "error", "ended"] as const) {
    setState(state);
    expect(book()).toBeNull();
  }
});

test("karta z poprzedniej rozmowy nie ma przycisku, bo agent nie zna tego auta", async () => {
  const conversation = new ScriptedConversation({ state: "listening", cars: [CAR] });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  await act(() => conversation.start());
  act(() => conversation.show({ state: "listening" }));
  expect(screen.getAllByRole("article")).toHaveLength(1);
  expect(screen.queryByRole("button", { name: /Umów jazdę/ })).toBeNull();
});

test("lista innych aut ma ich dane i przyciski, a pustej nie widać", () => {
  const juke = { ...CAR, id: 2, model: "Juke" };
  const conversation = new ScriptedConversation({ state: "speaking", cars: [CAR] });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  const list = () => screen.queryByRole("region", { name: "Posiadamy również:" });
  const setState = (state: ConversationState) => act(() => conversation.show({ state }));
  expect(list()).toBeNull();

  act(() => conversation.show({ others: [juke] }));
  expect(within(list()!).getAllByRole("listitem").map((item) => item.textContent?.replace(/\s/g, " "))).toEqual([
    "Wczytuję autoNissan Juke52 000 zł2015 · 70 403 km · benzynaZapytajUmów jazdęFot. Jan Testowy, CC BY 2.0, zmienione",
  ]);
  expect(within(list()!).getByText("Zdjęcia poglądowe")).toBeTruthy();
  expect(screen.getAllByRole("article")).toHaveLength(1);

  fireEvent.click(button("Zapytaj: Nissan Juke"));
  fireEvent.click(button("Umów jazdę: Nissan Juke"));
  expect([conversation.asked, conversation.booked]).toEqual([[2], [2]]);
  setState("connecting");
  for (const name of ["Zapytaj: Nissan Juke", "Umów jazdę: Nissan Juke"]) {
    expect(button(name).getAttribute("aria-disabled")).toBe("true");
    fireEvent.click(button(name));
  }
  expect([conversation.asked, conversation.booked]).toEqual([[2], [2]]);

  setState("ended");
  expect(within(list()!).getByRole("heading", { name: "Nissan Juke" })).toBeTruthy();
  expect(within(list()!).queryByRole("button")).toBeNull();
});

test("nowa rozmowa zostawia starą listę bez przycisków", async () => {
  const conversation = new ScriptedConversation({ state: "ended", cars: [CAR], others: [{ ...CAR, id: 2, model: "Juke" }] });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  await act(() => conversation.start());
  act(() => conversation.show({ state: "listening" }));
  expect(screen.getByRole("heading", { name: "Nissan Juke" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Nissan/ })).toBeNull();
});

test("podsumowanie jazdy pokazuje cały numer tylko do zapisu", () => {
  const conversation = new ScriptedConversation({ state: "listening", details: DRIVE });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  const summary = (name: string) =>
    screen.getByRole("region", { name }).textContent?.replace(/\s/g, " ");
  expect(summary("Sprawdź dane")).toBe(
    "Sprawdź daneAutoNissan QashqaiTerminW poniedziałek 4 stycznia o 10:00ImięAnna" +
      "Telefon601 234 045Powiedz „tak”, jeśli wszystko się zgadza.",
  );
  expect(screen.getByRole("status").textContent).toBe(
    "Słucham Sprawdź dane. Nissan Qashqai, W poniedziałek 4 stycznia o 10:00, Anna.",
  );

  const { phone: _, ...details } = DRIVE;
  act(() => conversation.show({ details: { ...details, state: "saved" } }));
  expect(summary("Jazda umówiona")).not.toMatch(/601|Telefon/);
  expect(screen.getByRole("status").textContent).toContain("Jazda umówiona. Nissan Qashqai");
});

test("prośba o kontakt pokazuje sprawę, a numer tylko do zapisu", () => {
  const conversation = new ScriptedConversation({ state: "listening", details: CONTACT });
  render(<App conversation={conversation} access={new ScriptedAccess()} />);
  const summary = (name: string) => screen.getByRole("region", { name }).textContent?.replace(/\s/g, " ");
  expect(summary("Sprawdź prośbę")).toBe(
    "Sprawdź prośbęSprawakredyt na Nissana QashqaiImięAnna" +
      "Telefon601 234 045Powiedz „tak”, jeśli wszystko się zgadza.",
  );
  expect(screen.getByRole("status").textContent).toBe(
    "Słucham Sprawdź prośbę. kredyt na Nissana Qashqai, Anna.",
  );

  const { phone: _, ...saved } = CONTACT;
  act(() => conversation.show({ details: { ...saved, state: "saved" } }));
  expect(summary("Prośba zapisana")).toBe("Prośba zapisanaSprawakredyt na Nissana QashqaiImięAnna");
});

test.each<[AccessState, string, string | null]>([
  ["missing", "Potrzebny jest link", null],
  ["invalid", "Ten link nie działa", null],
  ["expired", "Link stracił ważność", null],
  ["used_up", "Rozmowy są wykorzystane", null],
  ["busy", "Link jest chwilowo zajęty", "Sprawdź ponownie"],
  ["offline", "Brak połączenia z serwerem", "Spróbuj ponownie"],
])("wejście %s ma własny komunikat, a rozmowy nie da się zacząć", (state, title, action) => {
  const access = new ScriptedAccess({ state });
  const conversation = new ScriptedConversation();
  render(<App conversation={conversation} access={access} />);

  expect(screen.getByRole("heading", { name: title })).toBeTruthy();
  expect(screen.getByRole("status").textContent).toContain(`${title}. `);
  expect(screen.queryAllByRole("button").map((item) => item.textContent)).toEqual(action ? [action] : []);
  if (action) fireEvent.click(button(action));
  expect(access.checks).toBe(action ? 1 : 0);
  expect(conversation.getView().state).toBe("start");
});

test("przycisk startu czeka na sprawdzenie linku", () => {
  const access = new ScriptedAccess({ state: "checking" });
  render(<App conversation={new ScriptedConversation()} access={access} />);
  expect((button("Sprawdzam link") as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByRole("status").textContent).toBe("Sprawdzam link");
  act(() => access.show({ state: "active" }));
  expect((button("Zacznij rozmowę") as HTMLButtonElement).disabled).toBe(false);
});

test.each<[Partial<AccessView>, string]>([
  [{ remaining: 5 }, "Z tego linku zostało 5 rozmów."],
  [{ remaining: 4 }, "Z tego linku zostały 4 rozmowy."],
  [{ remaining: 1 }, "Z tego linku została 1 rozmowa."],
  [{ remaining: null, trial: true }, "Rozmowa próbna. Nie zużywa żadnego linku."],
])("na starcie widać, ile rozmów zostało: %o", (view, text) => {
  render(<App conversation={new ScriptedConversation()} access={new ScriptedAccess(view)} />);
  expect(screen.getByText(text)).toBeTruthy();
});

test("po ostatniej rozmowie znika przycisk nowej rozmowy", () => {
  const conversation = new ScriptedConversation({ state: "speaking" });
  const access = new ScriptedAccess({ remaining: 1 });
  render(<App conversation={conversation} access={access} />);
  // Trwającej rozmowy stan linku już nie dotyczy.
  act(() => access.show({ state: "invalid" }));
  expect(button("Zakończ")).toBeTruthy();
  expect(access.checks).toBe(0);

  act(() => conversation.show({ state: "ended", endReason: "time_limit" }));
  expect(access.checks).toBe(1);
  act(() => access.show({ state: "checking" }));
  expect(screen.queryByRole("button")).toBeNull();
  act(() => access.show({ state: "used_up", remaining: 0 }));
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByRole("status").textContent).toBe(
    "Rozmowa zakończona. Jedna rozmowa może trwać najwyżej 15 minut. Dziękujemy za rozmowę. " +
      "Z tego linku nie można już zacząć rozmowy. Poproś salon o nowy.",
  );
});

test("po przerwanej rozmowie brak sieci ma opis przerwy, a zużyty link własny", () => {
  const access = new ScriptedAccess({ state: "offline" });
  render(<App conversation={new ScriptedConversation({ state: "error" })} access={access} />);
  expect(button("Połącz ponownie")).toBeTruthy();
  act(() => access.show({ state: "used_up" }));
  expect(screen.getByRole("heading", { name: "Rozmowy są wykorzystane" })).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});
