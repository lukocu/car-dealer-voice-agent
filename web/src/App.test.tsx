import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { App } from "./App.tsx";
import type { ConversationState } from "./conversation/conversation.ts";
import { ScriptedConversation } from "./conversation/scripted.ts";
import { CAR } from "./conversation/testData.ts";

afterEach(cleanup);

test.each<[ConversationState, string, string]>([
  ["start", "Opowiedz, jakiego auta szukasz", "Zacznij rozmowę"],
  ["connecting", "Łączę", "Zakończ rozmowę"],
  ["listening", "Słucham", "Wyłącz mikrofon"],
  ["muted", "Mikrofon wyłączony", "Włącz mikrofon"],
  ["thinking", "Sprawdzam auta", "Wyłącz mikrofon"],
  ["speaking", "Mówię", "Wyłącz mikrofon"],
  ["denied", "Brak zgody na mikrofon", "Spróbuj ponownie"],
  ["error", "Połączenie przerwane", "Połącz ponownie"],
  ["ended", "Rozmowa zakończona", "Zacznij nową rozmowę"],
])("stan %s ma swój tekst i przycisk", (state, label, button) => {
  render(<App conversation={new ScriptedConversation({ state, muted: state === "muted" })} />);

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(label);
  expect(screen.getByRole("button", { name: button })).toBeTruthy();
  expect(screen.getByText("Rozmawiasz z asystentem AI")).toBeTruthy();
});

test("pokazuje napisy i auta w czasie rozmowy", () => {
  const conversation = new ScriptedConversation({ state: "speaking" });
  render(<App conversation={conversation} />);
  act(() =>
    conversation.show({
      captions: [{ id: "a", speaker: "agent", text: "Mam Nissana" }],
      cars: [CAR, { ...CAR, id: 2, model: "Juke", photo: null }],
    }),
  );

  expect(screen.getByText("Mam Nissana")).toBeTruthy();
  expect(screen.getByRole("img", { name: "Nissan Qashqai, zdjęcie poglądowe" })).toBeTruthy();
  expect(screen.getAllByRole("img")).toHaveLength(1);
  expect(screen.getByRole("heading", { name: "Nissan Juke" })).toBeTruthy();
  expect(document.body.textContent?.replace(/\s/g, " ")).toContain("52 000 zł");
});

test("przyciski prowadzą przez rozmowę", async () => {
  render(<App conversation={new ScriptedConversation()} />);
  const press = async (name: string) =>
    act(async () => void fireEvent.click(screen.getByRole("button", { name })));

  await press("Zacznij rozmowę");
  expect(screen.getByText("Łączę")).toBeTruthy();
  await press("Zakończ rozmowę");
  expect(screen.getByText("Rozmowa zakończona")).toBeTruthy();
});
