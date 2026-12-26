import { afterEach, expect, test, vi } from "vitest";
import { listConversations, logIn, logOut, readConversation, setContactHandled } from "./api.ts";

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
  [503, "Panel nie ma jeszcze PIN-u", "not-ready"],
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

test("PIN idzie tylko w treści pytania", async () => {
  const fetch = answerWith(204);
  await logIn("7391");

  const [address, options] = fetch.mock.calls[0]!;
  expect(address).toBe("/api/staff/login");
  expect(options).toMatchObject({ method: "POST", body: '{"pin":"7391"}' });
});

test("zmiana prośby wysyła tylko jej numer i nowy stan", async () => {
  const fetch = answerWith(204);
  await setContactHandled(3, false);

  const [address, options] = fetch.mock.calls[0]!;
  expect(address).toBe("/api/staff/contacts/3/handled");
  expect(options).toMatchObject({ method: "PUT", body: '{"handled":false}' });
});
