import { expect, test } from "vitest";
import { dayText, lengthText, phoneText, shortTermText, termText, timeText } from "./format.ts";

test("dzień i godzina są w czasie salonu", () => {
  // 23:30 w Londynie to już następny dzień w Warszawie.
  const at = "2026-01-05T23:30:00+00:00";
  expect(timeText(at)).toBe("0:30");
  expect(termText(at)).toBe("Wtorek, 6 stycznia, 0:30");
  expect(shortTermText(at)).toBe("wt., 6 sty, 0:30");
});

test.each([
  ["2026-01-06T00:10:00+01:00", "Dzisiaj"],
  ["2026-01-05T23:50:00+01:00", "Wczoraj"],
  ["2026-01-04T12:00:00+01:00", "Niedziela, 4 stycznia"],
])("%s to %s", (at, text) => {
  expect(dayText(at, new Date("2026-01-06T00:30:00+01:00"))).toBe(text);
});

test("wczoraj działa także po zmianie czasu", () => {
  expect(dayText("2026-10-25T00:10:00+02:00", new Date("2026-10-26T00:20:00+01:00"))).toBe("Wczoraj");
});

test.each([
  [0, "0 s"],
  [45, "45 s"],
  [60, "1 min"],
  [200, "3 min"],
])("%i sekund to %s", (seconds, text) => {
  const start = Date.UTC(2026, 0, 5);
  expect(lengthText(new Date(start).toISOString(), new Date(start + seconds * 1000).toISOString())).toBe(text);
});

test("numer jest w trójkach", () => {
  expect(phoneText("500100200")).toBe("500\u00a0100\u00a0200");
});
