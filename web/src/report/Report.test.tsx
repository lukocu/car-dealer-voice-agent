import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import onGitHub from "../../../docs/raport-zaufanie/README.md?raw";
import { percent, usd } from "./format.ts";
import { Report } from "./Report.tsx";
import { type Results, results, severe, VARIANTS } from "./results.ts";

afterEach(cleanup);

const cells = (caption: string) =>
  within(screen.getByRole("table", { name: caption }))
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent));

test("werdykt jest pierwszy, razem z niekorzystnym wynikiem", () => {
  const { container } = render(<Report results={results} />);
  const top = container.querySelector("header")?.textContent;

  expect(top).toContain("Jeszcze nie w pełni");
  for (const text of ["87,5%", "93,5%", "8,91 USD", "próg 90%"]) expect(top).toContain(text);
});

test("strona, plik na GitHub i results.json mają te same liczby", () => {
  const { container } = render(<Report results={results} />);
  const shown = cells("Wyniki czterech wariantów");
  const page = container.textContent;

  VARIANTS.forEach(({ key, name, model }, place) => {
    const one = results.warianty[key];
    const row = [
      percent(one.poprawne_udzial),
      percent(results.po_poprawce_kontroli.warianty[key].poprawne_udzial),
      String(severe(one)),
    ];
    expect(shown[place]).toEqual([name, ...row]);
    expect(onGitHub).toContain(`| ${name} (${model}) | ${row.join(" | ")} | ${usd(one.miesiac_usd)} |`);
    expect(page).toContain(usd(one.miesiac_usd));
  });
  for (const [topic, right, after] of cells("Poprawne rozmowy obecnego agenta według tematu"))
    expect(onGitHub).toContain(`| ${topic} | ${right} | ${after} |`);
  for (const [heard, right] of cells("Co rozpoznaje Deepgram Nova-3")) expect(onGitHub).toContain(`| ${heard} | ${right} |`);
  // Każda liczba z miejscem po przecinku na stronie jest też w pliku.
  for (const value of page?.match(/\d+,\d+/g) ?? []) expect(onGitHub).toContain(value);
  for (const one of results.przyklady) expect(onGitHub).toContain(one.mowi_agent);
});

test("każdy wykres ma podpisy z wartościami", () => {
  render(<Report results={results} />);
  const charts = screen.getAllByRole("figure");

  expect(charts).toHaveLength(4);
  for (const chart of charts)
    for (const row of within(chart).getAllByRole("listitem")) expect(row.textContent).toMatch(/\d/);
});

test("wynik odsłuchu zastępuje zapowiedź", () => {
  const heard: Results = {
    ...results,
    glosy: {
      ...results.glosy,
      odsluch: {
        wygrane: { google: 6, elevenlabs: 11, bez_roznicy: 3 },
        bledy_wymowy: { google: 1, elevenlabs: 2 },
        pierwszy_fragment_s: { google: 0.12, elevenlabs: 0.34 },
        cisza_na_poczatku_s: { google: 0.35, elevenlabs: 0.05 },
      },
    },
  };
  const { rerender } = render(<Report results={{ ...results, glosy: { ...results.glosy, odsluch: null } }} />);
  expect(screen.getByText(/jeszcze się nie odbył/)).toBeTruthy();

  rerender(<Report results={heard} />);
  expect(screen.queryByText(/jeszcze się nie odbył/)).toBeNull();
  expect(cells("Wynik odsłuchu w ciemno")[1]).toEqual(["ElevenLabs v4 Turbo", "11", "2", "0,34 s", "0,05 s"]);
  expect(screen.getByText(/Bez różnicy: 3 z 20 par/)).toBeTruthy();
});
