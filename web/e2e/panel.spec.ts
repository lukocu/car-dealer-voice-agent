import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page, type Route } from "@playwright/test";
import type { AccessLink, CalendarStatus, ContactRequest, Conversation, ConversationRow, DriveTerm, MoveProblem, Rating } from "../src/panel/api.ts";

// Wszystkie rozmowy, imiona i numery są zmyślone.
const NOW = new Date("2026-01-08T15:00:00+01:00");
const PHONE = "500100200";
const DRIVE: DriveTerm = { car_name: "Kia Sportage", starts_at: "2026-01-10T10:00:00+01:00", state: "booked" };
const CALENDAR: CalendarStatus = { enabled: true, waiting: 0, out_of_date: false, changes_refused: false, refused_moves: [] };
const CREDIT: ContactRequest = {
  id: 3,
  client_name: "Marek",
  matter: "kredyt na Mazdę 6",
  created_at: "2026-01-08T14:22:00+01:00",
  conversation_id: null,
  is_example: false,
  phone: "500200300",
  handled_at: null,
};
const PRICE: ContactRequest = {
  id: 2,
  client_name: "Ola",
  matter: "rozmowa o cenie Kii Sportage",
  created_at: "2026-01-07T17:42:00+01:00",
  conversation_id: 7,
  is_example: false,
  phone: "500300400",
  handled_at: null,
};
const DRIVE_RATING: Rating = {
  level: "hot",
  basis: "Klient umówił jazdę próbną: Kia Sportage.",
  reason: null,
  reason_detail: null,
  by_ai: false,
};
const RATING: Rating = {
  level: "warm",
  basis: "Klient szuka rodzinnego SUV-a do 70 000 zł.",
  reason: "price",
  reason_detail: "Kia Sportage za 62 000 zł była dla klienta za droga.",
  by_ai: true,
};
const TALK: Conversation = {
  id: 7,
  started_at: "2026-01-08T14:20:00+01:00",
  ended_at: "2026-01-08T14:24:10+01:00",
  is_example: false,
  drives: [{ ...DRIVE, client_name: "Anna", phone: PHONE }],
  contacts: [],
  rating: DRIVE_RATING,
  messages: [
    { role: "assistant", text: "Dzień dobry, tu asystent AI salonu. Jakiego auta Państwo szukają?", at: "2026-01-08T14:20:05+01:00", interrupted: false },
    { role: "client", text: "Szukam rodzinnego SUV-a do 70 tysięcy.", at: "2026-01-08T14:20:15+01:00", interrupted: false },
    { role: "assistant", text: "Kia Sportage z 2014 roku kosztuje 62 000 zł i ma", at: "2026-01-08T14:20:25+01:00", interrupted: true },
    { role: "client", text: "Chcę się nią przejechać w sobotę o dziesiątej.", at: "2026-01-08T14:20:40+01:00", interrupted: false },
    { role: "assistant", text: "Podsumowuję: Kia Sportage, w sobotę 10 stycznia o 10:00, imię Anna, numer telefonu 500 100 200. Czy wszystko się zgadza?", at: "2026-01-08T14:23:20+01:00", interrupted: false },
    { role: "client", text: "Tak, zgadza się.", at: "2026-01-08T14:23:50+01:00", interrupted: false },
    { role: "assistant", text: "Jazda zapisana. Do zobaczenia w salonie.", at: "2026-01-08T14:24:00+01:00", interrupted: false },
  ],
};
/** Rozmowa bez jazdy. Skończyła się 35 minut przed NOW, chyba że test poda inaczej. */
const noDrive = (rating: Rating | null, endedAt = TALK.ended_at): Conversation => ({
  ...TALK,
  drives: [],
  rating,
  ended_at: endedAt,
});
const ROWS: ConversationRow[] = [
  { id: 7, started_at: TALK.started_at, ended_at: TALK.ended_at, first_words: TALK.messages[1]!.text, drives: [DRIVE], has_contact: false, is_example: false, rating: { level: "hot", reason: null } },
  { id: 6, started_at: "2026-01-08T11:05:00+01:00", ended_at: "2026-01-08T11:05:40+01:00", first_words: "Dzień dobry, czy macie Octavię w kombi z automatem i hakiem, najlepiej z niskim przebiegiem i od pierwszego właściciela?", drives: [], has_contact: false, is_example: false, rating: null },
  { id: 5, started_at: "2026-01-07T17:40:00+01:00", ended_at: "2026-01-07T17:43:00+01:00", first_words: "Ile kosztuje najtańsze auto z automatem?", drives: [], has_contact: false, is_example: true, rating: { level: "warm", reason: "price" } },
  { id: 4, started_at: "2026-01-05T09:15:00+01:00", ended_at: "2026-01-05T09:20:00+01:00", first_words: "Chciałbym obejrzeć Golfa.", drives: [{ car_name: "Volkswagen Golf", starts_at: "2026-01-09T12:00:00+01:00", state: "booked" }], has_contact: false, is_example: false, rating: { level: "hot", reason: null } },
];
const LINKS: AccessLink[] = [
  { id: 4, label: "Zofia, Kia Ceed", created_at: "2026-01-08T10:00:00+01:00", expires_at: "2026-01-22T10:00:00+01:00", state: "active", remaining: 4 },
  { id: 3, label: "Tomasz", created_at: "2026-01-06T10:00:00+01:00", expires_at: "2026-01-20T10:00:00+01:00", state: "used_up", remaining: 0 },
  { id: 2, label: "Komis Pod Lipą", created_at: "2026-01-05T10:00:00+01:00", expires_at: "2026-01-19T10:00:00+01:00", state: "disabled", remaining: 5 },
  { id: 1, label: "Hanna", created_at: "2025-12-20T10:00:00+01:00", expires_at: "2026-01-03T10:00:00+01:00", state: "expired", remaining: 3 },
];
const CODE = "zmyslony-kod-do-testu1";
const MANY = Array.from({ length: 40 }, (_, index) => ({ ...ROWS[1]!, id: 100 - index }));

/** Udawany serwer. Test może zmienić każdą odpowiedź, także na kod błędu. */
class Server {
  pin = "7391";
  session = false;
  rows: ConversationRow[] | number = ROWS;
  talk: Conversation | number = TALK;
  contacts: ContactRequest[] = [];
  calendar: CalendarStatus | number = CALENDAR;
  links: AccessLink[] = [];
  linksProblem = 0;
  linkChangeProblem = 0;
  linkRequests: unknown[] = [];
  contactsProblem = 0;
  changeProblem = 0;
  login = 0;
  logout = 204;
  detail = "";
  wait: Promise<void> | null = null;

  async answer(route: Route) {
    await this.wait;
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/staff", "");
    const send = (body: unknown) =>
      typeof body === "number"
        ? route.fulfill(body === 204 ? { status: 204 } : { status: body, json: { detail: this.detail } })
        : route.fulfill({ json: body });
    if (path === "/login") {
      if (this.login) return send(this.login);
      this.session = request.postDataJSON().pin === this.pin;
      return send(this.session ? 204 : 401);
    }
    if (!this.session) return send(401);
    if (path === "/logout") {
      if (this.logout === 204) this.session = false;
      return send(this.logout);
    }
    if (path.startsWith("/contacts")) return send(this.answerContact(path, request.postDataJSON()));
    if (path === "/calendar") return send(this.calendar);
    if (path.startsWith("/links")) return send(this.answerLink(request.method(), path, request.postDataJSON()));
    return send(path === "/conversations" ? this.rows : this.talk);
  }

  answerLink(method: string, path: string, body: { label: string } | null): unknown {
    if (method === "GET") return this.linksProblem || structuredClone(this.links);
    this.linkRequests.push([path, body]);
    if (this.linkChangeProblem) return this.linkChangeProblem;
    if (body) {
      const link: AccessLink = { ...LINKS[0]!, id: 9 + this.links.length, label: body.label, remaining: 5 };
      this.links = [link, ...this.links];
      return { ...link, code: CODE };
    }
    const link = this.links.find(({ id }) => path === `/links/${id}/disabled`);
    if (!link) return 404;
    link.state = "disabled";
    return 204;
  }

  answerContact(path: string, body: { handled: boolean } | null): unknown {
    const contact = this.contacts.find(({ id }) => String(id) === path.split("/")[2]);
    if (body) {
      if (this.changeProblem) return this.changeProblem;
      if (!contact) return 404;
      contact.handled_at = body.handled ? NOW.toISOString() : null;
      return 204;
    }
    if (this.contactsProblem) return this.contactsProblem;
    if (path !== "/contacts") return contact ?? 404;
    // Prawdziwy serwer też nie wysyła numeru na listę.
    return this.contacts
      .filter((one) => !one.handled_at)
      .map((one) => ({ ...one, phone: undefined, handled_at: undefined }));
  }
}

/** Każdy test sprawdza też konsolę, pamięć przeglądarki i to, że nic nie idzie do internetu. */
const test = base.extend<{ server: Server }>({
  server: async ({ page, baseURL, context }, runTest) => {
    const server = new Server();
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => {
      // Odmowę serwera przeglądarka sama wpisuje do konsoli jako błąd.
      if (message.text().startsWith("Failed to load resource")) return;
      if (["error", "warning"].includes(message.type())) problems.push(message.text());
    });
    await page.route("**/*", (route) => {
      const url = route.request().url();
      if (/livekit/i.test(url)) problems.push(`Biblioteka rozmowy w panelu: ${url}`);
      if (url.startsWith(baseURL!) || url.startsWith("data:")) return route.fallback();
      problems.push(`Połączenie na zewnątrz: ${url}`);
      return route.abort();
    });
    await page.route("**/api/staff/**", (route) => server.answer(route));
    await page.clock.install({ time: NOW });
    await runTest(server);
    expect(problems).toEqual([]);
    expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0);
    expect(await context.cookies()).toEqual([]);
  },
});

const isWide = () => test.info().project.name === "komputer";
const heading = (page: Page, name: string) => page.getByRole("heading", { name, exact: true });
const row = (page: Page, text: string) => page.getByRole("link", { name: text });
const pin = (page: Page) => page.getByLabel("PIN");
const click = (page: Page, name: string) => page.getByRole("button", { name, exact: true }).click();

async function open(page: Page, server: Server, address = "") {
  server.session = true;
  await page.goto(`/panel/${address}`);
}

async function expectGoodScreen(page: Page) {
  const layout = await page.evaluate(() => ({
    wide: [document.documentElement, ...document.querySelectorAll(".list, .page")]
      .filter((element) => element.scrollWidth > element.clientWidth)
      .map((element) => element.className),
    // Przewija się lista i rozmowa, a nie cała strona pod nimi.
    tall:
      document.querySelector(".workspace") !== null &&
      document.documentElement.scrollHeight > document.documentElement.clientHeight,
    small: [...document.querySelectorAll("button, input, a")]
      .filter((element) => {
        const { width, height } = element.getBoundingClientRect();
        return width > 0 && (width < 44 || height < 44);
      })
      .map((element) => element.textContent),
  }));
  expect(layout).toEqual({ wide: [], tall: false, small: [] });
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
}

test("logowanie, rozmowa i wylogowanie", async ({ page, server }) => {
  await page.goto("/panel/");
  await expect(pin(page)).toBeFocused();
  await expect(pin(page)).toHaveAttribute("autocomplete", "current-password");
  await expect(pin(page)).toHaveAttribute("inputmode", "numeric");
  await expectGoodScreen(page);

  await pin(page).fill(server.pin);
  await page.keyboard.press("Enter");
  await expect(heading(page, "Rozmowy")).toBeVisible();
  await expectGoodScreen(page);

  await row(page, "Szukam rodzinnego").click();
  await expect(page.getByText("Chcę się nią przejechać")).toBeVisible();
  await expect(page.getByRole("link", { name: "500 100 200" })).toHaveAttribute("href", `tel:+48${PHONE}`);
  await expect(page.getByText("Sobota, 10 stycznia, 10:00")).toBeVisible();
  await expect(page.getByText("przerwane")).toHaveCount(1);
  await expectGoodScreen(page);

  if (!isWide()) await page.getByRole("link", { name: "Rozmowy" }).click();
  await click(page, "Wyloguj");
  await expect(pin(page)).toBeVisible();
  // „Wstecz” wraca do adresu rozmowy, ale jej treści już nie ma.
  await page.goBack();
  await expect(pin(page)).toBeVisible();
  await expect(page.getByText("Chcę się nią przejechać")).toHaveCount(0);
  await expect(page.getByText("Anna")).toHaveCount(0);
});

test("lista ma dni, jazdy i przykład, ale bez imienia i numeru", async ({ page, server }) => {
  await open(page, server);

  for (const day of ["Dzisiaj", "Wczoraj", "Poniedziałek, 5 stycznia"]) {
    await expect(heading(page, day)).toBeVisible();
  }
  await expect(row(page, "Szukam rodzinnego")).toContainText("14:20 4 min");
  await expect(row(page, "Szukam rodzinnego")).toContainText("Kia Sportage, sob., 10 sty, 10:00");
  await expect(row(page, "Octavię")).toContainText("Bez umówionej jazdy");
  await expect(row(page, "najtańsze")).toContainText("Przykład");
  const text = await page.locator("body").innerText();
  expect(text).not.toContain("Anna");
  expect(text.replace(/\s/g, "")).not.toContain(PHONE);
});

const LOGIN_ERRORS: [string, number, string, string][] = [
  ["zły PIN", 401, "", "Ten PIN nie pasuje. Spróbuj jeszcze raz."],
  ["blokada", 429, "", "Za dużo błędnych prób. Spróbuj ponownie za 15 minut."],
  ["brak PIN-u w bazie", 503, "Panel nie ma jeszcze PIN-u", "Panel nie jest jeszcze gotowy."],
  ["awaria", 503, "Baza chwilowo nie działa", "Nie udało się zalogować."],
];
for (const [name, status, detail, text] of LOGIN_ERRORS) {
  test(`logowanie: ${name}`, async ({ page, server }) => {
    Object.assign(server, { login: status, detail });
    await page.goto("/panel/");
    await pin(page).fill("0000");
    await click(page, "Zaloguj się");

    await expect(page.getByRole("alert")).toContainText(text);
    await expect(pin(page)).toBeFocused();
    await expectGoodScreen(page);
  });
}

test("niepełny PIN nie idzie do serwera", async ({ page, server }) => {
  server.login = 500;
  await page.goto("/panel/");
  await pin(page).fill("73");
  await click(page, "Zaloguj się");

  await expect(page.getByRole("alert")).toHaveText("Wpisz 4 cyfry.");
});

test("pusta lista mówi, kiedy pojawi się rozmowa", async ({ page, server }) => {
  server.rows = [];
  await open(page, server);

  await expect(heading(page, "Nie ma jeszcze rozmów")).toBeVisible();
  await expectGoodScreen(page);

  // Nowa rozmowa pojawia się bez odświeżania strony.
  server.rows = ROWS;
  await page.clock.runFor(10_000);
  await expect(row(page, "Szukam rodzinnego")).toBeVisible();
});

test("awaria nie wygląda jak pusta lista", async ({ page, server }) => {
  server.rows = 503;
  await open(page, server);

  await expect(heading(page, "Nie mogę teraz pokazać rozmów")).toBeVisible();
  await expect(page.getByText("Nie ma jeszcze rozmów")).toHaveCount(0);
  await expectGoodScreen(page);

  server.rows = ROWS;
  await click(page, "Spróbuj ponownie");
  await expect(row(page, "Szukam rodzinnego")).toBeVisible();
});

test("późniejsza awaria zostawia listę i mówi, że jest nieświeża", async ({ page, server }) => {
  await open(page, server);
  await expect(row(page, "Szukam rodzinnego")).toBeVisible();
  server.rows = 503;
  await page.clock.runFor(10_000);

  await expect(page.getByText("Nie mogę odświeżyć listy.")).toBeVisible();
  await expect(row(page, "Szukam rodzinnego")).toBeVisible();
  await expectGoodScreen(page);
});

test("wczytywanie jest opisane słowami", async ({ page, server }) => {
  let finish = () => {};
  server.wait = new Promise((resolve) => (finish = resolve));
  await open(page, server, "#/rozmowa/7");
  await expect(heading(page, "Wczytuję rozmowy")).toBeVisible();
  await expectGoodScreen(page);
  finish();
  await expect(page.getByText("Chcę się nią przejechać")).toBeVisible();

  server.wait = new Promise((resolve) => (finish = resolve));
  await page.evaluate(() => (location.hash = "#/rozmowa/6"));
  await expect(heading(page, "Wczytuję rozmowę")).toBeVisible();
  await expect(page.getByText("Chcę się nią przejechać")).toHaveCount(0);
  finish();
});

test("brak rozmowy i awaria rozmowy mają różne napisy", async ({ page, server }) => {
  server.talk = 404;
  await open(page, server, "#/rozmowa/999");
  await expect(heading(page, "Nie ma tej rozmowy")).toBeVisible();
  await expectGoodScreen(page);

  server.talk = 503;
  await page.reload();
  await expect(heading(page, "Nie mogę teraz pokazać tej rozmowy")).toBeVisible();
  await expectGoodScreen(page);
  server.talk = TALK;
  await click(page, "Spróbuj ponownie");
  await expect(page.getByText("Chcę się nią przejechać")).toBeVisible();
});

test("po końcu sesji treść znika sama, a po logowaniu wraca ta sama rozmowa", async ({ page, server }) => {
  await open(page, server, "#/rozmowa/7");
  await expect(page.getByText("Chcę się nią przejechać")).toBeVisible();

  server.session = false;
  await page.clock.runFor(10_000);
  await expect(page.getByText("Sesja się skończyła. Zaloguj się ponownie.")).toBeVisible();
  await expect(page.getByText("Chcę się nią przejechać")).toHaveCount(0);

  await pin(page).fill(server.pin);
  await page.keyboard.press("Enter");
  await expect(page.getByText("Chcę się nią przejechać")).toBeVisible();
});

test("nieudane wylogowanie nie udaje udanego", async ({ page, server }) => {
  server.logout = 503;
  await open(page, server);
  await click(page, "Wyloguj");

  await expect(page.getByText("Nie udało się wylogować. Spróbuj ponownie.")).toBeVisible();
  await expect(heading(page, "Rozmowy")).toBeVisible();
});

test("klawiatura: rozmowa, powrót i ten sam wiersz", async ({ page, server }) => {
  server.rows = [...MANY, ...ROWS];
  await open(page, server);
  await row(page, "Szukam rodzinnego").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("article")).toBeFocused();
  await expect(page.getByText("Chcę się nią przejechać")).toBeVisible();
  await expect(row(page, "Szukam rodzinnego")).toBeVisible({ visible: isWide() });

  await page.goBack();
  await expect(row(page, "Szukam rodzinnego")).toBeFocused();
  await expect(row(page, "Szukam rodzinnego")).toBeInViewport({ ratio: 1 });

  await page.keyboard.press("Tab");
  await expect(row(page, "Octavię").last()).toBeFocused();
});

test("długa rozmowa przewija się, a powrót zostaje pod ręką", async ({ page, server }) => {
  const long = "Ten samochód ma klimatyzację dwustrefową i czujniki parkowania. ".repeat(12) + "a".repeat(200);
  const messages = Array.from({ length: 40 }, (_, index) => ({ ...TALK.messages[index % 2]!, text: `${index}. ${long}` }));
  server.talk = { ...TALK, messages };
  server.rows = MANY;
  await open(page, server, "#/rozmowa/7");
  await expect(page.locator(".message")).toHaveCount(40);
  // Czcionka doczytana w trakcie przewijania zmienia wysokość rozmowy.
  await page.evaluate(() => document.fonts.ready);
  await page.getByRole("article").focus();
  await page.keyboard.press("End");

  await expect(page.locator(".message").last()).toBeInViewport();
  if (!isWide()) await expect(page.getByRole("link", { name: "Rozmowy" })).toBeInViewport({ ratio: 1 });
  await expectGoodScreen(page);
});

test("przykład jest podpisany i nie dzwoni", async ({ page, server }) => {
  server.talk = { ...TALK, is_example: true };
  await open(page, server, "#/rozmowa/7");

  await expect(page.getByText("Ta rozmowa jest zmyślona")).toBeVisible();
  await expect(page.getByRole("article").getByText("Przykład")).toBeVisible();
  await expect(page.locator("[href^=tel]")).toHaveCount(0);
});

const chance = (page: Page) => page.getByRole("region", { name: "Szansa na sprzedaż" });

test.describe("szansa na sprzedaż", () => {
  test("lista ma ocenę i powód, a rozmowa bez oceny nie ma znacznika", async ({ page, server }) => {
    const labels: [ConversationRow["rating"], string, string][] = [
      [{ level: "hot", reason: "wants_person" }, "Gorący", "Woli rozmowę z pracownikiem"],
      [{ level: "warm", reason: "no_car" }, "Ciepły", "Brak pasującego auta"],
      [{ level: "cold", reason: "only_asking" }, "Zimny", "Tylko pytał"],
      [{ level: "unclear", reason: null }, "Za mało danych", "Bez umówionej jazdy"],
    ];
    server.rows = labels.map(([rating], index) => ({ ...ROWS[2]!, id: index + 1, first_words: `Rozmowa ${index}`, rating }));
    server.rows.push(ROWS[1]!, ROWS[0]!);
    await open(page, server, isWide() ? "#/rozmowa/3" : "");

    for (const [index, [, level, reason]] of labels.entries()) {
      await expect(row(page, `Rozmowa ${index}`).locator(".level")).toHaveText(level);
      await expect(row(page, `Rozmowa ${index}`).locator(".row__no-drive")).toContainText(reason);
    }
    await expect(page.locator(".list").getByText("Bez umówionej jazdy")).toHaveCount(2);
    await expect(row(page, "Octavię").locator(".level")).toHaveCount(0);
    await expect(row(page, "Szukam rodzinnego").locator(".level")).toHaveText("Gorący");
    await expect(row(page, "Rozmowa 1")).toHaveAccessibleName(/Szansa na sprzedaż: Ciepły .*Powód braku jazdy: Brak/);
    await expectGoodScreen(page);
  });

  test("otwarta rozmowa wyjaśnia ocenę nad zapisem", async ({ page, server }) => {
    server.talk = noDrive(RATING);
    await open(page, server, "#/rozmowa/7");

    for (const text of ["Ciepły", RATING.basis!, "Powód braku jazdy", "Za wysoka cena", RATING.reason_detail!]) {
      await expect(chance(page).getByText(text, { exact: true })).toBeVisible();
    }
    await expect(chance(page)).toContainText("Ocena AI na podstawie rozmowy");
    await expect(page.getByRole("article").getByText("Bez umówionej jazdy")).toHaveCount(0);
    const [rated, words] = [await chance(page).boundingBox(), await page.locator(".messages").boundingBox()];
    expect(rated!.y + rated!.height).toBeLessThanOrEqual(words!.y);
    await expectGoodScreen(page);
  });

  test("jazda, przykład i za krótka rozmowa mają własne napisy", async ({ page, server }) => {
    await open(page, server, "#/rozmowa/7");
    await expect(chance(page)).toContainText("Klient umówił jazdę próbną: Kia Sportage.");
    await expect(chance(page)).not.toContainText("AI");
    await expect(chance(page)).not.toContainText("Powód braku jazdy");

    server.talk = { ...noDrive({ ...RATING, reason: "not_said", reason_detail: null, by_ai: false }), is_example: true };
    await page.reload();
    await expect(chance(page)).toContainText("Nie podano powodu");
    await expect(chance(page)).not.toContainText("AI");

    server.talk = noDrive({ level: "unclear", basis: null, reason: null, reason_detail: null, by_ai: true });
    await page.reload();
    await expect(chance(page)).toContainText("Za mało danych");
    await expect(chance(page)).toContainText("Rozmowa była za krótka, żeby ocenić szansę.");
    await expect(page.getByRole("article").getByText("Bez umówionej jazdy")).toBeVisible();
    await expectGoodScreen(page);
  });

  test("ocena pojawia się sama i nie przesuwa czytanego zdania", async ({ page, server }) => {
    const messages = Array.from({ length: 40 }, (_, index) => ({ ...TALK.messages[index % 2]!, text: `Zdanie ${index}` }));
    const fresh = { ...noDrive(null, "2026-01-08T14:59:50+01:00"), messages };
    server.talk = fresh;
    await open(page, server, "#/rozmowa/7");
    await expect(chance(page)).toContainText("Ocena w przygotowaniu");
    await expectGoodScreen(page);
    await page.evaluate(() => document.fonts.ready);
    const read = page.getByText("Zdanie 20", { exact: true });
    await read.evaluate((element) => element.scrollIntoView({ block: "center" }));
    const before = await read.boundingBox();

    server.talk = { ...fresh, rating: RATING };
    await page.clock.runFor(10_000);
    await expect(chance(page)).toContainText("Za wysoka cena");
    expect(Math.abs((await read.boundingBox())!.y - before!.y)).toBeLessThan(2);
    await expect(page.getByRole("article")).toBeFocused();
  });

  test("po 15 minutach panel nie obiecuje oceny i przestaje pytać", async ({ page, server }) => {
    server.talk = noDrive(null, "2026-01-08T14:45:30+01:00");
    let asked = 0;
    page.on("request", (request) => (asked += Number(request.url().endsWith("/conversations/7"))));
    await open(page, server, "#/rozmowa/7");
    await expect(chance(page)).toContainText("Ocena w przygotowaniu");

    // Awaria też nie przedłuża obietnicy.
    server.talk = 503;
    await page.clock.runFor(40_000);
    await expect(chance(page)).toContainText("Tej rozmowy nie udało się jeszcze ocenić");
    await expectGoodScreen(page);
    const before = asked;
    expect(before).toBeGreaterThan(2);
    await page.clock.runFor(60_000);
    expect(asked).toBe(before);
  });

  test("długie zdania mieszczą się na ekranie", async ({ page, server }) => {
    server.talk = noDrive({ ...RATING, basis: "a".repeat(200), reason_detail: "bardzo długie zdanie ".repeat(9) });
    await open(page, server, "#/rozmowa/7");
    await expect(chance(page)).toContainText("aaa");
    await expectGoodScreen(page);
  });
});

const contact = (page: Page, name: string) => page.getByRole("listitem").filter({ hasText: name });
const section = (page: Page) => page.getByRole("region", { name: "Do kontaktu" });

test.describe("kalendarz", () => {
  const PROBLEMS: [string, Partial<CalendarStatus>, string][] = [
    ["jedna jazda czeka", { waiting: 1 }, "1 jazdy nie ma jeszcze w kalendarzu. Program próbuje ponownie."],
    ["dwie jazdy czekają", { waiting: 2 }, "2 jazd nie ma jeszcze w kalendarzu. Program próbuje ponownie."],
    ["kalendarz nie odpowiada", { out_of_date: true }, "Nie mam połączenia z kalendarzem, więc przeniesienia i odwołania jazd jeszcze nie dotarły."],
    ["Google odrzuca zmiany", { changes_refused: true }, "Google nie przyjmuje części zmian w kalendarzu, więc mogą w nim zostać stare terminy i dane klientów. Sprawdź, czy program nadal ma prawo zmieniać wydarzenia."],
    ["obie rzeczy naraz", { waiting: 5, out_of_date: true }, "5 jazd nie ma jeszcze w kalendarzu. Nie mam połączenia z kalendarzem, więc przeniesienia i odwołania jazd jeszcze nie dotarły."],
  ];
  for (const [name, problem, text] of PROBLEMS) {
    test(name, async ({ page, server }) => {
      server.calendar = { ...CALENDAR, ...problem };
      await open(page, server);

      await expect(page.getByText(text, { exact: true })).toBeVisible();
      await expect(row(page, "Szukam rodzinnego")).toBeVisible();
      await expectGoodScreen(page);

      server.calendar = CALENDAR;
      await page.clock.runFor(10_000);
      await expect(page.getByText(text)).toHaveCount(0);
    });
  }

  test("odrzucone przeniesienie ma auto, obowiązujący termin i powód", async ({ page, server }) => {
    const reasons: [MoveProblem, string][] = [
      ["past", "wybrany termin już minął"],
      ["not_full_hour", "jazda musi zaczynać się o pełnej godzinie"],
      ["closed", "w wybranym czasie salon jest zamknięty"],
      ["all_day", "wpis całodniowy nie ma godziny"],
      ["car_busy", "w wybranym czasie to auto ma inną jazdę"],
      ["client_busy", "w wybranym czasie ten klient ma inną jazdę"],
      ["full", "w wybranym czasie są już dwie jazdy"],
    ];
    const refused_moves = reasons.map(([reason], index) => ({
      car_name: `Kia Ceed ${index}`,
      starts_at: DRIVE.starts_at,
      reason,
    }));
    server.calendar = { ...CALENDAR, refused_moves };
    await open(page, server);

    const box = page.getByRole("region", { name: "Tych jazd nie da się przenieść" });
    await expect(box.getByRole("listitem")).toHaveText(
      reasons.map(([, text], index) => `Kia Ceed ${index} Zostaje sob., 10 sty, 10:00, bo ${text}.`),
    );
    await expectGoodScreen(page);
  });

  for (const calendar of [CALENDAR, { ...CALENDAR, enabled: false }]) {
    test(`bez problemu nie ma komunikatu, włączony: ${calendar.enabled}`, async ({ page, server }) => {
      server.calendar = calendar;
      await open(page, server);

      await expect(row(page, "Szukam rodzinnego")).toBeVisible();
      await expect(page.getByText(/kalendarz/i)).toHaveCount(0);
      await expect(page.locator(".refused")).toHaveCount(0);
    });
  }

  test("awaria tej części nie chowa rozmów ani próśb", async ({ page, server }) => {
    server.contacts = [structuredClone(CREDIT)];
    server.calendar = 503;
    await open(page, server);

    await expect(page.getByText("Nie mogę sprawdzić stanu kalendarza.")).toBeVisible();
    await expect(row(page, "Szukam rodzinnego")).toBeVisible();
    await expect(heading(page, "Do kontaktu 1")).toBeVisible();
    await expectGoodScreen(page);
  });

  test("jazda umówiona, przeniesiona i odwołana różnią się słowami", async ({ page, server }) => {
    const drives = (["booked", "moved", "cancelled"] as const).map((state, index) => ({
      ...TALK.drives[0]!,
      state,
      car_name: ["Kia Sportage", "Skoda Octavia", "Audi A3"][index]!,
    }));
    server.rows = [{ ...ROWS[0]!, drives }];
    server.talk = { ...TALK, drives };
    await open(page, server);

    const link = row(page, "Szukam rodzinnego");
    for (const text of ["Jazda umówiona: Kia", "Jazda przeniesiona: Skoda", "Jazda odwołana: Audi"]) {
      await expect(link).toContainText(text);
    }
    await expect(link).toContainText("Gorący");
    // Zmianę widać, a zwykłą jazdę nazywa słowami tylko czytnik ekranu.
    await expect(link.locator(".sr-only", { hasText: /^Jazda/ })).toHaveText(["Jazda umówiona: "]);
    await expectGoodScreen(page);

    await link.focus();
    await page.keyboard.press("Enter");
    await expect(heading(page, "Jazda umówiona")).toBeVisible();
    await expect(heading(page, "Jazda przeniesiona")).toBeVisible();
    await expect(heading(page, "Jazda odwołana")).toBeVisible();
    await expectGoodScreen(page);
  });

  test("zmiana w kalendarzu odświeża otwartą rozmowę", async ({ page, server }) => {
    await open(page, server, "#/rozmowa/7");
    await expect(heading(page, "Jazda umówiona")).toBeVisible();

    const moved = { state: "moved", starts_at: "2026-01-12T13:00:00+01:00" } as const;
    server.rows = [{ ...ROWS[0]!, drives: [{ ...DRIVE, ...moved }] }];
    server.talk = { ...TALK, drives: [{ ...TALK.drives[0]!, ...moved }] };
    await page.clock.runFor(10_000);

    await expect(heading(page, "Jazda przeniesiona")).toBeVisible();
    await expect(page.getByText("Poniedziałek, 12 stycznia, 13:00")).toBeVisible();
  });
});

test.describe("prośby o kontakt", () => {
  test.beforeEach(({ server }) => {
    server.contacts = [{ ...CREDIT }, { ...PRICE }];
  });

  test("prośby są nad rozmowami, a numer dopiero po rozwinięciu", async ({ page, server }) => {
    await open(page, server);
    await expect(section(page).getByRole("heading")).toHaveText("Do kontaktu2");
    await expect(contact(page, "Marek")).toContainText("kredyt na Mazdę 6");
    await expect(contact(page, "Marek")).toContainText("Dzisiaj, 14:22");
    await expect(contact(page, "Ola")).toContainText("Wczoraj, 17:42");
    const [requests, talk] = [await section(page).boundingBox(), await row(page, "Szukam rodzinnego").boundingBox()];
    expect(requests!.y + requests!.height).toBeLessThanOrEqual(talk!.y);
    expect((await page.locator("body").innerText()).replace(/\s/g, "")).not.toMatch(/500[23]00/);
    await expectGoodScreen(page);

    await contact(page, "Ola").getByRole("button", { name: "rozmowa o cenie" }).click();
    await expect(page.getByRole("link", { name: "500 300 400" })).toHaveAttribute("href", "tel:+48500300400");
    await contact(page, "Marek").getByRole("button", { name: "kredyt" }).click();
    await expect(contact(page, "Marek")).toContainText("Rozmowa jeszcze trwa albo nie została zapisana");
    await expectGoodScreen(page);

    // Po zakończeniu rozmowy link pojawia się sam, a prośba zostaje rozwinięta.
    const button = contact(page, "Marek").getByRole("button", { name: "kredyt" });
    await button.focus();
    server.contacts[0]!.conversation_id = 6;
    await page.clock.runFor(10_000);
    await expect(contact(page, "Marek").getByRole("link", { name: "Otwórz rozmowę" })).toHaveAttribute("href", "#/rozmowa/6");
    await expect(button).toBeFocused();
    await expect(button).toHaveAttribute("aria-expanded", "true");
  });

  test("załatwiona prośba zostaje z „Cofnij” do odświeżenia strony", async ({ page, server }) => {
    await open(page, server);
    const change = (name: string) => contact(page, "Marek").getByRole("button", { name });
    await change("Załatwione: Marek").focus();
    await page.keyboard.press("Enter");
    await expect(change("Cofnij: Marek")).toBeFocused();
    await expect(section(page).getByRole("heading")).toHaveText("Do kontaktu1");
    await page.clock.runFor(10_000);
    await expect(contact(page, "Marek")).toContainText("Załatwione");
    await expectGoodScreen(page);

    await page.keyboard.press("Enter");
    await expect(change("Załatwione: Marek")).toBeFocused();
    await expect(section(page).getByRole("heading")).toHaveText("Do kontaktu2");
    expect(server.contacts[0]!.handled_at).toBeNull();

    for (const name of ["Marek", "Ola"]) await click(page, `Załatwione: ${name}`);
    await expect(section(page).getByRole("heading")).toHaveText("Do kontaktu");
    await page.reload();
    await expect(row(page, "Szukam rodzinnego")).toBeVisible();
    await expect(section(page)).toHaveCount(0);
  });

  test("lista pobrana przed kliknięciem nie cofa załatwionej prośby", async ({ page, server }) => {
    await open(page, server);
    await expect(section(page)).toBeVisible();
    let finish = () => {};
    const late = new Promise<void>((resolve) => (finish = resolve));
    const old = JSON.stringify(server.answerContact("/contacts", null));
    await page.route("**/api/staff/contacts", async (route) => {
      await late;
      await route.fulfill({ body: old, contentType: "application/json" });
    }, { times: 1 });
    await page.clock.runFor(10_000);
    await click(page, "Załatwione: Marek");
    await expect(contact(page, "Marek").getByRole("button", { name: "Cofnij" })).toBeVisible();
    const answered = page.waitForResponse("**/api/staff/contacts");
    finish();
    await answered;
    await page.clock.runFor(100);
    await expect(contact(page, "Marek").getByRole("button", { name: "Cofnij" })).toBeVisible();
    await expect(section(page).getByRole("heading")).toHaveText("Do kontaktu1");
  });

  test("nieudana zmiana zostawia prośbę i mówi o tym", async ({ page, server }) => {
    server.changeProblem = 503;
    await open(page, server);
    await click(page, "Załatwione: Marek");
    await expect(contact(page, "Marek").getByRole("alert")).toHaveText("Nie udało się zapisać. Spróbuj ponownie.");
    await expect(section(page).getByRole("heading")).toHaveText("Do kontaktu2");
    await expectGoodScreen(page);

    server.changeProblem = 0;
    await click(page, "Załatwione: Marek");
    await expect(contact(page, "Marek").getByRole("alert")).toHaveText("");
    server.changeProblem = 404;
    await click(page, "Załatwione: Ola");
    await expect(contact(page, "Ola").getByRole("alert")).toContainText("Tej prośby już nie ma.");
  });

  test("awaria jednej listy nie chowa drugiej", async ({ page, server }) => {
    server.rows = 503;
    await open(page, server);
    await expect(contact(page, "Marek")).toBeVisible();
    await expect(heading(page, "Nie mogę teraz pokazać rozmów")).toBeVisible();
    await expectGoodScreen(page);

    server.rows = ROWS;
    server.contactsProblem = 503;
    await page.clock.runFor(10_000);
    await expect(row(page, "Szukam rodzinnego")).toBeVisible();
    await expect(contact(page, "Marek")).toBeVisible();
    await expect(page.getByText("Nie mogę odświeżyć próśb o kontakt.")).toBeVisible();
    await contact(page, "Marek").getByRole("button", { name: "kredyt" }).click();
    await expect(contact(page, "Marek")).toContainText("Nie mogę teraz pokazać numeru.");
    server.contactsProblem = 0;
    await click(page, "Spróbuj ponownie");
    await expect(page.getByRole("link", { name: "500 200 300" })).toBeVisible();
  });

  test("prośba działa bez żadnej rozmowy", async ({ page, server }) => {
    server.rows = [];
    await open(page, server);
    await expect(contact(page, "Marek")).toBeVisible();
    await expect(heading(page, "Nie ma jeszcze rozmów")).toBeVisible();
    await expectGoodScreen(page);
  });

  test("koniec sesji przy zmianie zabiera prośby z ekranu", async ({ page, server }) => {
    await open(page, server);
    await expect(section(page)).toBeVisible();
    server.session = false;
    await click(page, "Załatwione: Marek");
    await expect(page.getByText("Sesja się skończyła. Zaloguj się ponownie.")).toBeVisible();
    await expect(page.getByText("Marek")).toHaveCount(0);
  });

  test("z prośby do rozmowy i z powrotem", async ({ page, server }) => {
    server.rows = ROWS.map((one) => ({ ...one, has_contact: one.id === 7 }));
    server.talk = { ...TALK, contacts: [PRICE, { ...CREDIT, handled_at: NOW.toISOString() }] };
    await open(page, server);
    await expect(row(page, "Szukam rodzinnego")).toContainText("Prośba o kontakt");
    await contact(page, "Ola").getByRole("button", { name: "rozmowa o cenie" }).click();
    const link = contact(page, "Ola").getByRole("link", { name: "Otwórz rozmowę" });
    await link.focus();
    await page.keyboard.press("Enter");

    const request = page.getByRole("article").getByRole("region", { name: "Prośba o kontakt: rozmowa o cenie" });
    await expect(request).toContainText("Czeka");
    await expect(request.getByRole("link")).toHaveAttribute("href", "tel:+48500300400");
    await expect(page.getByRole("region", { name: "Prośba o kontakt: kredyt" })).toContainText("Załatwiona");
    await expectGoodScreen(page);

    if (isWide()) {
      // Otwarta rozmowa pokazuje zmianę zrobioną na liście obok.
      server.talk = { ...TALK, contacts: [{ ...PRICE, handled_at: NOW.toISOString() }] };
      await click(page, "Załatwione: Ola");
      await expect(request).toContainText("Załatwiona");
    }
    await page.goBack();
    await expect(link).toBeFocused();
  });

  test("przykład jest podpisany i nie dzwoni", async ({ page, server }) => {
    server.contacts = [{ ...PRICE, is_example: true }];
    await open(page, server);
    await contact(page, "Ola").getByRole("button", { name: "Przykład" }).click();
    await expect(contact(page, "Ola")).toContainText("500 300 400");
    await expect(page.locator("[href^=tel]")).toHaveCount(0);
  });

  test("długa sprawa i wiele próśb mieszczą się na ekranie", async ({ page, server }) => {
    server.contacts = Array.from({ length: 12 }, (_, id) => ({ ...CREDIT, id, matter: "bardzodługiesłowo".repeat(7) }));
    await open(page, server);
    await expect(contact(page, "Marek")).toHaveCount(12);
    await expectGoodScreen(page);
  });
});

test("rozmowa próbna otwiera się z listy", async ({ page, server }) => {
  await open(page, server);
  const trial = page.getByRole("link", { name: "Rozmowa próbna" });
  await expect(trial).toBeInViewport({ ratio: 1 });
  await expect(trial).toHaveAttribute("href", "/#proba");
  await expectGoodScreen(page);
});

test.describe("linki", () => {
  const link = (page: Page, label: string) => page.locator(".link").filter({ hasText: label });
  const createLink = async (page: Page, label: string) => {
    await page.getByLabel("Podpis linku").fill(label);
    await page.keyboard.press("Enter");
  };

  test("zakładka otwiera się z listy, a powrót wraca na przycisk", async ({ page, server }) => {
    server.links = structuredClone(LINKS);
    await open(page, server);
    const tab = page.getByRole("link", { name: "Linki" });
    await tab.focus();
    await page.keyboard.press("Enter");

    await expect(page).toHaveURL(/#\/linki$/);
    await expect(page.getByRole("article", { name: "Linki dla klientów" })).toBeFocused();
    await expect(row(page, "Szukam rodzinnego")).toBeVisible({ visible: isWide() });
    for (const [label, state, remaining] of [
      ["Zofia", "Działa", "Pozostałe rozmowy: 4. Ważny do: czw., 22 sty, 10:00"],
      ["Tomasz", "Wykorzystany", "Pozostałe rozmowy: 0."],
      ["Komis", "Wyłączony", "Pozostałe rozmowy: 5."],
      ["Hanna", "Wygasł", "Ważny do: sob., 3 sty, 10:00"],
    ] as const) {
      await expect(link(page, label)).toContainText(state);
      await expect(link(page, label)).toContainText(remaining);
    }
    await expect(page.getByRole("button", { name: /^Wyłącz/ })).toHaveCount(2);
    await expectGoodScreen(page);

    await page.goBack();
    await expect(tab).toBeFocused();
  });

  test("nowy link widać raz i można go skopiować", async ({ page, server }) => {
    await page.addInitScript(() => {
      const clipboard = { writeText: async (text: string) => void Object.assign(window, { copied: text }) };
      Object.defineProperty(navigator, "clipboard", { value: clipboard });
    });
    await open(page, server, "#/linki");
    await expect(heading(page, "Nie ma jeszcze linków")).toBeVisible();
    await expectGoodScreen(page);
    await createLink(page, "Zofia");

    const address = `${new URL(page.url()).origin}/#kod=${CODE}`;
    await expect(heading(page, "Link gotowy: Zofia")).toBeVisible();
    await expect(page.getByLabel("Link do wysłania")).toHaveValue(address);
    await expect(page.getByText("Później nie da się go ponownie pokazać.")).toBeVisible();
    await expect(page.getByText("Ten link zadziała tylko na tym komputerze")).toBeVisible();
    await expect(page.getByRole("button", { name: "Kopiuj" })).toBeFocused();
    await expect(page.getByLabel("Podpis linku")).toHaveValue("");
    await expect(link(page, "Zofia")).toContainText("Pozostałe rozmowy: 5.");
    expect(server.linkRequests).toEqual([["/links", { label: "Zofia" }]]);

    await page.keyboard.press("Enter");
    await expect(page.getByText("Skopiowano.")).toBeVisible();
    expect(await page.evaluate(() => (window as unknown as { copied: string }).copied)).toBe(address);
    await expectGoodScreen(page);

    // Odświeżenie listy nie zabiera linku, ale wyjście z zakładki już tak.
    await page.clock.runFor(10_000);
    await expect(page.getByLabel("Link do wysłania")).toBeVisible();
    await page.evaluate(() => (location.hash = "#/"));
    await page.evaluate(() => (location.hash = "#/linki"));
    await expect(link(page, "Zofia")).toBeVisible();
    await expect(page.getByLabel("Link do wysłania")).toHaveCount(0);
  });

  for (const blocked of ["brak schowka", "odmowa"]) {
    test(`bez dostępu do schowka link jest zaznaczony: ${blocked}`, async ({ page, server }) => {
      await page.addInitScript((missing) => {
        const refuse = { writeText: () => Promise.reject(new DOMException("nie", "NotAllowedError")) };
        Object.defineProperty(navigator, "clipboard", { value: missing ? undefined : refuse });
      }, blocked === "brak schowka");
      await open(page, server, "#/linki");
      await createLink(page, "Zofia");
      await click(page, "Kopiuj");

      await expect(page.getByText("Przeglądarka nie pozwala kopiować.")).toBeVisible();
      await expect(page.getByText("Skopiowano.")).toHaveCount(0);
      const field = page.getByLabel("Link do wysłania");
      await expect(field).toBeFocused();
      const selected = await field.evaluate((element: HTMLInputElement) =>
        element.value.slice(element.selectionStart!, element.selectionEnd!),
      );
      expect(selected).toMatch(new RegExp(`/#kod=${CODE}$`));
      await expectGoodScreen(page);
    });
  }

  test("wyłączenie wymaga drugiego kliknięcia", async ({ page, server }) => {
    await open(page, server, "#/linki");
    await createLink(page, "Zofia");
    const first = page.getByRole("button", { name: "Wyłącz: Zofia" });
    const second = page.getByRole("button", { name: "Potwierdź wyłączenie: Zofia" });
    server.linkRequests = [];

    // Szybkie podwójne kliknięcie to jeszcze nie potwierdzenie.
    await first.dblclick();
    await expect(second).toBeVisible();
    await expectGoodScreen(page);
    await click(page, "Anuluj: Zofia");
    await expect(first).toBeFocused();
    expect(server.linkRequests).toEqual([]);

    await page.keyboard.press("Enter");
    await expect(second).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(link(page, "Zofia")).toContainText("Wyłączony");
    await expect(link(page, "Zofia")).toBeFocused();
    await expect(link(page, "Zofia").getByRole("button")).toHaveCount(0);
    // Wyłączonego linku nie ma już po co kopiować.
    await expect(page.getByLabel("Link do wysłania")).toHaveCount(0);
    expect(server.linkRequests).toHaveLength(1);
  });

  test("lista pobrana przed wyłączeniem nie przywraca linku", async ({ page, server }) => {
    server.links = structuredClone(LINKS);
    await open(page, server, "#/linki");
    await expect(link(page, "Zofia")).toBeVisible();
    let finish = () => {};
    const late = new Promise<void>((resolve) => (finish = resolve));
    await page.route("**/api/staff/links", async (route) => {
      await late;
      await route.fulfill({ json: LINKS });
    }, { times: 1 });
    await page.clock.runFor(10_000);
    await page.getByRole("button", { name: "Wyłącz: Zofia" }).focus();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Enter");
    await expect(link(page, "Zofia")).toContainText("Wyłączony");
    const answered = page.waitForResponse(async (response) => (await response.text()).includes('"active"'));
    finish();
    await answered;
    await page.clock.runFor(100);
    await expect(link(page, "Zofia")).toContainText("Wyłączony");
  });

  test("nieudane zmiany mówią o tym i niczego nie udają", async ({ page, server }) => {
    server.links = structuredClone(LINKS);
    server.linkChangeProblem = 503;
    await open(page, server, "#/linki");
    await createLink(page, "  ");
    await expect(page.getByRole("alert").filter({ hasText: "Wpisz podpis." })).toBeVisible();
    expect(server.linkRequests).toEqual([]);

    await createLink(page, "Zofia");
    await expect(page.getByText("Nie udało się utworzyć linku. Spróbuj ponownie.")).toBeVisible();
    await expect(page.getByLabel("Podpis linku")).toHaveValue("Zofia");
    await expect(page.getByLabel("Podpis linku")).toBeFocused();
    await expect(page.getByLabel("Link do wysłania")).toHaveCount(0);

    await click(page, "Wyłącz: Tomasz");
    await page.getByRole("button", { name: "Potwierdź wyłączenie: Tomasz" }).press("Enter");
    await expect(link(page, "Tomasz")).toContainText("Nie udało się wyłączyć linku. Spróbuj ponownie.");
    await expect(link(page, "Tomasz")).toContainText("Wykorzystany");
    await expectGoodScreen(page);
  });

  test("awaria linków nie chowa rozmów i nie wygląda jak pusta lista", async ({ page, server }) => {
    server.linksProblem = 503;
    await open(page, server, "#/linki");
    await expect(heading(page, "Nie mogę teraz pokazać linków")).toBeVisible();
    await expect(page.getByText("Nie ma jeszcze linków")).toHaveCount(0);
    await expect(row(page, "Szukam rodzinnego")).toBeVisible({ visible: isWide() });
    await expectGoodScreen(page);

    server.links = structuredClone(LINKS);
    server.linksProblem = 0;
    await click(page, "Spróbuj ponownie");
    await expect(link(page, "Zofia")).toBeVisible();
    server.linksProblem = 503;
    await page.clock.runFor(10_000);
    await expect(page.getByText("Nie mogę odświeżyć linków.")).toBeVisible();
    await expect(link(page, "Zofia")).toBeVisible();
    await page.evaluate(() => (location.hash = "#/"));
    await expect(row(page, "Szukam rodzinnego")).toBeVisible();
  });

  test("koniec sesji zamyka zakładkę", async ({ page, server }) => {
    await open(page, server, "#/linki");
    await createLink(page, "Zofia");
    await expect(page.getByLabel("Link do wysłania")).toBeVisible();
    server.session = false;
    await page.clock.runFor(10_000);

    await expect(page.getByText("Sesja się skończyła. Zaloguj się ponownie.")).toBeVisible();
    await expect(page.getByText("Zofia")).toHaveCount(0);
  });

  test("długie podpisy i wiele linków mieszczą się na ekranie", async ({ page, server }) => {
    server.links = Array.from({ length: 25 }, (_, id) => ({ ...LINKS[0]!, id, label: "bardzodługipodpis".repeat(4).slice(0, 60) }));
    await open(page, server, "#/linki");
    await expect(page.locator(".link")).toHaveCount(25);
    await createLink(page, "b".repeat(80));
    await expect(heading(page, `Link gotowy: ${"b".repeat(60)}`)).toBeVisible();
    await page.getByRole("button", { name: /^Wyłącz/ }).first().click();
    await expectGoodScreen(page);
  });
});

test.describe("telefon w innej strefie", () => {
  test.use({ timezoneId: "America/New_York" });
  test("godziny są z salonu", async ({ page, server }) => {
    await open(page, server);
    await expect(row(page, "Szukam rodzinnego")).toContainText("14:20");
    await expect(row(page, "Szukam rodzinnego")).toContainText("sob., 10 sty, 10:00");
  });
});
