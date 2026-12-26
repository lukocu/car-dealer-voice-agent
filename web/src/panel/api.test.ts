import { afterEach, expect, test, vi } from "vitest";
import { listConversations, logIn, logOut, readConversation } from "./api.ts";

afterEach(() => vi.unstubAllGlobals());

function answerWith(status: number, body?: unknown) {
  const fetch = vi.fn(async (_address: string, _options: RequestInit) =>
    new Response(body === undefined ? null : JSON.stringify(body), { status }),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

test("udane odpowiedzi przechodzą dalej", async () => {
  answerWith(200, []);
  expect(await listConversations()).toEqual({ data: [] });

  answerWith(204);
  expect(await logOut()).toEqual({ data: undefined });
});

test.each([
  [401, "Zaloguj się", "no-session"],
  [404, "Nie ma takiej rozmowy", "missing"],
  [429, "Za dużo prób", "blocked"],
  [503, "Panel nie ma jeszcze hasła", "not-ready"],
  [503, "Baza chwilowo nie działa", "failure"],
  [500, "", "failure"],
])("kod %i „%s” to %s", async (status, detail, problem) => {
  answerWith(status, { detail });
  expect(await readConversation(1)).toEqual({ problem });
});

test("brak sieci i obca odpowiedź to awaria, a nie pusta lista", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));
  expect(await listConversations()).toEqual({ problem: "failure" });

  vi.stubGlobal("fetch", async () => new Response("<html>"));
  expect(await listConversations()).toEqual({ problem: "failure" });
});

test("hasło idzie tylko w treści pytania", async () => {
  const fetch = answerWith(204);
  await logIn("zmyślone hasło");

  const [address, options] = fetch.mock.calls[0]!;
  expect(address).toBe("/api/staff/login");
  expect(options).toMatchObject({ method: "POST", body: '{"password":"zmyślone hasło"}' });
});
