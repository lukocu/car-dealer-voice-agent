import { expect, test } from "vitest";
import { parseDrive } from "./drive.ts";
import { DRIVE } from "./testData.ts";

const read = (drive: unknown, version: unknown = 1) => parseDrive(JSON.stringify({ version, drive }));

test("czyta jazdę do sprawdzenia, zapisaną i brak jazdy", () => {
  expect(read(DRIVE)).toEqual({ version: 1, drive: DRIVE });
  expect(read(null, 3)).toEqual({ version: 3, drive: null });
  const { phone: _, ...details } = DRIVE;
  // Numer przy zapisanej jeździe nie trafia dalej.
  expect(read({ ...DRIVE, state: "saved" })).toEqual({
    version: 1,
    drive: { ...details, state: "saved" },
  });
});

test.each([
  { state: "inny" },
  { car_id: "1" },
  { car: "" },
  { term: 5 },
  { name: null },
  { phone: undefined },
  { phone: "601 234 045" },
])("odrzuca całość, gdy jedno pole jest złe: %o", (change) => {
  expect(read({ ...DRIVE, ...change })).toBeNull();
});

test("odrzuca zły zapis i brak wersji", () => {
  expect(parseDrive("{")).toBeNull();
  expect(parseDrive("[]")).toBeNull();
  expect(read(DRIVE, "1")).toBeNull();
  expect(read(undefined)).toBeNull();
});
