import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App.tsx";
import { type ConversationState, SILENCE_MS } from "./conversation/conversation.ts";
import { ScriptedConversation } from "./conversation/scripted.ts";
import { CAR } from "./conversation/testData.ts";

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
  ["ended", "Rozmowa zakończona. Dziękujemy za rozmowę.", "Zacznij nową rozmowę"],
])("stan %s ma swój tekst i przycisk", (state, announcement, name) => {
  render(<App conversation={new ScriptedConversation({ state, muted: state === "muted" })} />);

  expect(screen.getByRole("status").textContent).toBe(announcement);
  expect(button(name)).toBeTruthy();
  expect(screen.getByText("Rozmawiasz z asystentem AI")).toBeTruthy();
});

test("niedziałający mikrofon ma własny opis", () => {
  render(<App conversation={new ScriptedConversation({ state: "denied", microphoneFailed: true })} />);
  expect(screen.getByRole("heading", { name: "Mikrofon nie działa" })).toBeTruthy();
  expect(button("Spróbuj ponownie")).toBeTruthy();
});

test("przycisk mikrofonu pokazuje wyłączenie także wtedy, gdy agent mówi", () => {
  render(<App conversation={new ScriptedConversation({ state: "speaking", muted: true })} />);
  expect(button("Mikrofon").getAttribute("aria-pressed")).toBe("false");
});

test("zablokowany dźwięk ma przycisk, który znika po włączeniu", async () => {
  render(<App conversation={new ScriptedConversation({ state: "speaking", audioBlocked: true })} />);
  expect(screen.getByRole("status").textContent).toContain("Przeglądarka zablokowała dźwięk.");
  await act(async () => void fireEvent.click(button("Włącz dźwięk")));
  expect(screen.queryByRole("button", { name: "Włącz dźwięk" })).toBeNull();
});

test("karta pokazuje dane auta, a „Teraz omawiane” idzie za głosem", () => {
  const conversation = new ScriptedConversation({ state: "speaking" });
  render(<App conversation={conversation} />);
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
  render(<App conversation={new ScriptedConversation({ state: "listening", cars: [CAR] })} />);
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
  render(<App conversation={conversation} />);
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
    render(<App conversation={conversation} />);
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
