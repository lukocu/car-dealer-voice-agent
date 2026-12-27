import { expect, test } from "vitest";
import { parseDetails } from "./details.ts";
import { CONTACT, DRIVE } from "./testData.ts";

const read = (details: unknown, version: unknown = 1) => parseDetails(JSON.stringify({ version, details }));

test.each([DRIVE, CONTACT])("czyta dane do sprawdzenia i zapisane: $kind", (checked) => {
  expect(read(checked)).toEqual({ version: 1, details: checked });
  const { phone: _, ...details } = checked;
  // Numer po zapisie nie trafia dalej.
  expect(read({ ...checked, state: "saved" })).toEqual({
    version: 1,
    details: { ...details, state: "saved" },
  });
});

test("czyta brak danych", () => {
  expect(read(null, 3)).toEqual({ version: 3, details: null });
});

test.each([
  { state: "inny" },
  { kind: "inny" },
  { kind: undefined },
  { kind: "contact" },
  { car_id: "1" },
  { car: "" },
  { term: 5 },
  { name: null },
  { phone: undefined },
  { phone: "601 234 045" },
])("odrzuca całą jazdę, gdy jedno pole jest złe: %o", (change) => {
  expect(read({ ...DRIVE, ...change })).toBeNull();
});

test.each([{ kind: "drive" }, { matter: " " }, { matter: undefined }, { name: "" }, { phone: "601" }])(
  "odrzuca całą prośbę, gdy jedno pole jest złe: %o",
  (change) => {
    expect(read({ ...CONTACT, ...change })).toBeNull();
  },
);

test("odrzuca zły zapis i brak wersji", () => {
  expect(parseDetails("{")).toBeNull();
  expect(parseDetails("[]")).toBeNull();
  expect(read(DRIVE, "1")).toBeNull();
  expect(read(undefined)).toBeNull();
});
