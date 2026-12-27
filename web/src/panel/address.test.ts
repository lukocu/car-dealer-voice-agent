import { expect, test } from "vitest";
import { accessLink, isOnlyHere } from "./address.ts";

test("kod jest po znaku #, więc nie trafia do serwera", () => {
  const link = new URL(accessLink("https://salon.example", "zmyslony-kod"));
  expect(link.href).toBe("https://salon.example/#kod=zmyslony-kod");
  expect(link.pathname + link.search).toBe("/");
});

test.each([
  ["http://localhost:5173", true],
  ["http://127.0.0.1:8000", true],
  ["http://[::1]:8000", true],
  ["https://salon.example", false],
  ["http://192.168.1.5:8000", false],
])("%s działa tylko na tym komputerze: %s", (address, only) => {
  expect(isOnlyHere(new URL(address).hostname)).toBe(only);
});
