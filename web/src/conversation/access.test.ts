import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { AccessRefused, LinkAccess } from "./access.ts";

const CODE = "zmyslony-kod-do-testu1";
const openLogin = vi.fn();
const print = (["log", "info", "warn", "error"] as const).map((name) => vi.spyOn(console, name));
const listen = vi.spyOn(window, "addEventListener");

const answer = (body: unknown, status = 200) =>
  vi.mocked(fetch).mockResolvedValueOnce(Response.json(body, { status }));
const flush = () => new Promise((resolve) => setTimeout(resolve));

async function open(hash: string) {
  window.location.hash = hash;
  // jsdom zgłasza zmianę adresu z opóźnieniem.
  await flush();
  const access = new LinkAccess(openLogin);
  await flush();
  return access;
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
  openLogin.mockReset();
});

afterEach(() => {
  // Strona z poprzedniego testu nie może odpowiadać na zmianę adresu w następnym.
  for (const [name, listener] of listen.mock.calls) window.removeEventListener(name, listener as EventListener);
  listen.mockClear();
  for (const spy of print) {
    expect(JSON.stringify(spy.mock.calls)).not.toContain(CODE);
    spy.mockClear();
  }
  vi.unstubAllGlobals();
});

test("kod idzie w treści pytania i zostaje w adresie strony", async () => {
  answer({ state: "active", remaining: 3 });
  const access = await open(`#kod=${CODE}`);

  expect(access.getView()).toEqual({ state: "active", remaining: 3, trial: false });
  const [address, options] = vi.mocked(fetch).mock.calls[0]!;
  expect(address).toBe("/api/link");
  expect(options).toMatchObject({ method: "POST", body: JSON.stringify({ code: CODE }) });
  expect(window.location.hash).toBe(`#kod=${CODE}`);
});

test.each(["", "#", "#kod=", "#inne", "#probax"])("adres „%s” nie ma kodu i nie pyta serwera", async (hash) => {
  const access = await open(hash);
  expect(access.getView().state).toBe("missing");
  expect(fetch).not.toHaveBeenCalled();
});

test.each<[unknown, number, string]>([
  [{ state: "invalid", remaining: 0 }, 200, "invalid"],
  [{ state: "expired", remaining: 2 }, 200, "expired"],
  [{ state: "used_up", remaining: 0 }, 200, "used_up"],
  [{ state: "busy", remaining: 1 }, 200, "busy"],
  [{ detail: "Niepoprawne dane" }, 422, "invalid"],
  [{ detail: "Za długie" }, 413, "invalid"],
  [{ detail: "Baza chwilowo nie działa" }, 503, "offline"],
  [{ state: "checking", remaining: 1 }, 200, "offline"],
  ["inna strona", 200, "offline"],
])("odpowiedź %o (%i) daje stan %s", async (body, status, state) => {
  answer(body, status);
  expect((await open(`#kod=${CODE}`)).getView().state).toBe(state);
});

test("brak sieci daje stan bez połączenia, a ponowna próba sprawdza od nowa", async () => {
  vi.mocked(fetch).mockRejectedValueOnce(new TypeError("Failed to fetch"));
  const access = await open(`#kod=${CODE}`);
  expect(access.getView().state).toBe("offline");
  answer({ state: "active", remaining: 5 });
  await access.check();
  expect(access.getView().state).toBe("active");
});

test("inny kod w tej samej karcie sprawdza nowy link, a spóźniona odpowiedź przepada", async () => {
  let late: (response: Response) => void = () => {};
  vi.mocked(fetch).mockReturnValueOnce(new Promise((resolve) => (late = resolve)));
  const access = await open(`#kod=${CODE}`);
  expect(access.getView().state).toBe("checking");

  answer({ state: "expired", remaining: 5 });
  window.location.hash = "#kod=inny-zmyslony-kod";
  await flush();
  await flush();
  expect(access.getView().state).toBe("expired");
  late(Response.json({ state: "active", remaining: 5 }));
  await flush();
  expect(access.getView().state).toBe("expired");
});

test("start zajmuje miejsce kodem z adresu", async () => {
  answer({ state: "active", remaining: 5 });
  const access = await open(`#kod=${CODE}`);
  answer({ server_url: "wss://test", participant_token: "token" });

  expect(await access.requestSession()).toEqual({ url: "wss://test", token: "token" });
  const [address, options] = vi.mocked(fetch).mock.calls[1]!;
  expect(address).toBe("/api/session");
  expect(options).toMatchObject({ method: "POST", body: JSON.stringify({ code: CODE }) });
});

test("odmowa przy starcie podaje powód, a awaria jest zwykłym błędem", async () => {
  answer({ state: "active", remaining: 1 });
  const access = await open(`#kod=${CODE}`);
  answer({ detail: "used_up" }, 409);
  await expect(access.requestSession()).rejects.toBeInstanceOf(AccessRefused);
  expect(access.getView().state).toBe("used_up");

  for (const [body, status] of [[{}, 503], [{ detail: "nowy powód" }, 409], [{ server_url: 1 }, 200]] as const) {
    answer(body, status);
    const failure = await access.requestSession().catch((error: unknown) => error);
    expect(failure).toBeInstanceOf(Error);
    expect(failure).not.toBeInstanceOf(AccessRefused);
    expect(String(failure)).not.toContain(CODE);
  }
});

test.each([`#kod=${CODE}`, "#proba"])("start bez odpowiedzi serwera kończy się błędem (%#)", async (hash) => {
  answer({ state: "active", remaining: 1 });
  const access = await open(hash);
  const limit = new AbortController();
  const timeout = vi.spyOn(AbortSignal, "timeout").mockReturnValue(limit.signal);
  vi.mocked(fetch).mockImplementationOnce(
    (_, options) =>
      new Promise((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => reject(new DOMException("", "TimeoutError")));
      }),
  );
  const failure = access.requestSession().catch((error: unknown) => error);
  limit.abort();

  expect(await failure).toMatchObject({ name: "TimeoutError" });
  expect(timeout).toHaveBeenCalledWith(10_000);
  timeout.mockRestore();
});

test("rozmowa próbna korzysta z sesji panelu", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
  const access = await open("#proba");
  expect(access.getView()).toEqual({ state: "active", remaining: null, trial: true });
  answer({ server_url: "wss://test", participant_token: "token" });
  await access.requestSession();
  expect(vi.mocked(fetch).mock.calls.map(([address]) => address)).toEqual([
    "/api/staff/session",
    "/api/staff/session",
  ]);
  expect(openLogin).not.toHaveBeenCalled();
});

test("rozmowa próbna bez sesji odsyła do logowania, także przy starcie", async () => {
  answer({ detail: "Zaloguj się" }, 401);
  const access = await open("#proba");
  expect(openLogin).toHaveBeenCalledTimes(1);
  answer({ detail: "Zaloguj się" }, 401);
  await expect(access.requestSession()).rejects.toBeInstanceOf(AccessRefused);
  expect(openLogin).toHaveBeenCalledTimes(2);
});
