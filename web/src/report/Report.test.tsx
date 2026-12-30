import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import onGitHub from "../../../docs/raport-zaufanie/README.md?raw";
import { percent, usd } from "./format.ts";
import { Report } from "./Report.tsx";
import {
  fifth,
  fifthMistakes,
  fourth,
  fourthMistakes,
  type LaterResults,
  type Results,
  results,
  second,
  secondMistakes,
  severe,
  third,
  thirdMistakes,
  VARIANTS,
} from "./results.ts";

afterEach(cleanup);

const cells = (caption: string) =>
  within(screen.getByRole("table", { name: caption }))
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent));

const show = (shown = results, now = fifth) => (
  <Report
    results={shown}
    second={second}
    secondMistakes={secondMistakes}
    third={third}
    thirdMistakes={thirdMistakes}
    fourth={fourth}
    fourthMistakes={fourthMistakes}
    fifth={now}
    fifthMistakes={fifthMistakes}
  />
);

test("werdykt najnowszego testu jest pierwszy, a wcześniejsze testy zostają niżej", () => {
  const { container } = render(show());
  const top = container.querySelector("header")?.textContent;
  const lead = container.querySelector("header .verdict__lead")?.textContent ?? "brak";

  expect(top).toContain("Tak, według zasad tego testu.");
  for (const text of ["95,6%", "95%", "próg 90%, spełniony"]) expect(top).toContain(text);
  expect(top).not.toContain("brakuje");
  expect(onGitHub).toContain(`**Tak, według zasad tego testu.** ${lead}`);
  const [newer, last, now, before] = [...container.querySelectorAll(".verdict--earlier")].map((one) => one.textContent);
  for (const text of ["Czwarty test", "Wynik: jeszcze nie w pełni.", "89,8%", "92%"]) expect(newer).toContain(text);
  for (const text of ["Trzeci test", "Wynik: jeszcze nie w pełni.", "93,8%", "80%"]) expect(last).toContain(text);
  for (const text of ["Drugi test", "Wynik: jeszcze nie w pełni.", "87,1%", "62%"]) expect(now).toContain(text);
  expect(before).toContain("Pierwszy test");
  const first = container.querySelector(".verdict--first")?.textContent;
  for (const text of ["wcześniejszej wersji", "87,5%", "93,5%", "8,91 USD"]) expect(first).toContain(text);
});

test("werdykt zależy od wyniku", () => {
  const failed: LaterResults = {
    ...fifth,
    mozna_zaufac: false,
    poprawne_udzial: 0.88,
    grupy: { ...fifth.grupy, Terminy: { poprawne: 94, rozmowy: 100 } },
  };
  const { container, rerender } = render(show(results, failed));
  const top = () => container.querySelector("header")?.textContent;
  expect(top()).toContain("Jeszcze nie w pełni.");
  expect(top()).toContain("próg 90%, spełniony");
  expect(top()).toContain("próg 90%, więc jeszcze brakuje");

  rerender(show(results, { ...fifth, mozna_zaufac: false, grozne_bledy: { ceny: 1, terminy: 0, zgoda: 0 } }));
  expect(top()).toContain("Nie.W 275");
  expect(top()).toContain("popełniła groźne błędy: 1.");
});

test("testy od drugiego do piątego mają na stronie to samo, co w pliku na GitHub", () => {
  const { container } = render(show());

  for (const [test, place] of [["piątego", 1], ["czwartego", 2], ["trzeciego", 3], ["drugiego", 4]] as const) {
    const part = onGitHub.split(/^# /m)[place];
    for (const row of cells(`Poprawne rozmowy ${test} testu według tematu`))
      expect(part).toContain(`| ${row.join(" | ")} |`);
  }
  expect(cells("Wyniki pięciu testów")).toHaveLength(5);
  for (const [name, ...row] of cells("Wyniki pięciu testów")) {
    const line = onGitHub.split("\n").find((one) => one.startsWith(`| ${name} (`));
    expect(line).toContain(` | ${row.join(" | ")} |`);
  }
  const items = [...container.querySelectorAll("li")].map((one) => one.textContent);
  const all = [secondMistakes, thirdMistakes, fourthMistakes, fifthMistakes].flatMap((one) => [one.asystent, one.kontrola].flatMap(Object.values<string>));
  for (const text of all) {
    const item = items.find((one) => one?.endsWith(text)) ?? "brak";
    expect(onGitHub).toContain(item.replace(/^(\d z \d:)/, "- **$1**"));
  }
  for (const text of ["92,4%, a w terminach 94%. Liczy się", "99,1%, a w terminach 100%. Liczy się", "88,4%. Liczy się", "żadnej wypowiedzi ani zapisu."])
    for (const place of [container.textContent, onGitHub]) expect(place).toContain(text);
  // Zdania o blokadach są przy właściwym teście: od najnowszego.
  const stopped = onGitHub.match(/(?<=^- \*\*)Blokady:.*$/gm)?.map((one) => one.replace("**", ""));
  expect(items.filter((one) => one?.startsWith("Blokady:"))).toEqual(stopped);
  const caveat = "To inne rozmowy, więc część różnicy może wynikać z ich trudności.";
  for (const text of [container.textContent, onGitHub]) {
    expect(text).toContain(caveat);
    expect(text).not.toMatch(/Rozmowy były pisane|Scenariusze napisał|(?<!model )\bAI\b/);
  }
});

test("strona, plik na GitHub i results.json mają te same liczby", () => {
  const { container } = render(show());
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
  render(show());
  const charts = screen.getAllByRole("figure");

  expect(charts).toHaveLength(8);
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
  const { rerender } = render(show({ ...results, glosy: { ...results.glosy, odsluch: null } }));
  expect(screen.getByText(/jeszcze się nie odbył/)).toBeTruthy();

  rerender(show(heard));
  expect(screen.queryByText(/jeszcze się nie odbył/)).toBeNull();
  expect(cells("Wynik odsłuchu w ciemno")[1]).toEqual(["ElevenLabs v4 Turbo", "11", "2", "0,34 s", "0,05 s"]);
  expect(screen.getByText(/Bez różnicy: 3 z 20 par/)).toBeTruthy();
});
