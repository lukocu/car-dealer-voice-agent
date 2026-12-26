import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page, type Route } from "@playwright/test";
import type { Conversation, ConversationRow } from "../src/panel/api.ts";

// Wszystkie rozmowy, imiona i numery są zmyślone.
const NOW = new Date("2026-01-08T15:00:00+01:00");
const PHONE = "500100200";
const DRIVE = { car_name: "Kia Sportage", starts_at: "2026-01-10T10:00:00+01:00" };
const TALK: Conversation = {
  id: 7,
  started_at: "2026-01-08T14:20:00+01:00",
  ended_at: "2026-01-08T14:24:10+01:00",
  is_example: false,
  drives: [{ ...DRIVE, client_name: "Anna", phone: PHONE }],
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
const ROWS: ConversationRow[] = [
  { id: 7, started_at: TALK.started_at, ended_at: TALK.ended_at, first_words: TALK.messages[1]!.text, drives: [DRIVE], is_example: false },
  { id: 6, started_at: "2026-01-08T11:05:00+01:00", ended_at: "2026-01-08T11:05:40+01:00", first_words: "Dzień dobry, czy macie Octavię w kombi z automatem i hakiem, najlepiej z niskim przebiegiem i od pierwszego właściciela?", drives: [], is_example: false },
  { id: 5, started_at: "2026-01-07T17:40:00+01:00", ended_at: "2026-01-07T17:43:00+01:00", first_words: "Ile kosztuje najtańsze auto z automatem?", drives: [], is_example: true },
  { id: 4, started_at: "2026-01-05T09:15:00+01:00", ended_at: "2026-01-05T09:20:00+01:00", first_words: "Chciałbym obejrzeć Golfa.", drives: [{ car_name: "Volkswagen Golf", starts_at: "2026-01-09T12:00:00+01:00" }], is_example: false },
];
const MANY = Array.from({ length: 40 }, (_, index) => ({ ...ROWS[1]!, id: 100 - index }));

/** Udawany serwer. Test może zmienić każdą odpowiedź, także na kod błędu. */
class Server {
  pin = "7391";
  session = false;
  rows: ConversationRow[] | number = ROWS;
  talk: Conversation | number = TALK;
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
    return send(path === "/conversations" ? this.rows : this.talk);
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

test.describe("telefon w innej strefie", () => {
  test.use({ timezoneId: "America/New_York" });
  test("godziny są z salonu", async ({ page, server }) => {
    await open(page, server);
    await expect(row(page, "Szukam rodzinnego")).toContainText("14:20");
    await expect(row(page, "Szukam rodzinnego")).toContainText("sob., 10 sty, 10:00");
  });
});
