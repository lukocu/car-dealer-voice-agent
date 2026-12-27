import { readFile } from "node:fs/promises";
import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";
import type { AccessState, AccessView } from "../src/conversation/access.ts";
import type { Caption, Car, ConversationState, ConversationView, Details } from "../src/conversation/conversation.ts";
import { CAR, CONTACT, DRIVE } from "../src/conversation/testData.ts";

const PHOTOS = new URL("../../design/photos/", import.meta.url);
const PHOTO_LIST: { file: string; car_id: number }[] = JSON.parse(
  await readFile(new URL("../photos.json", PHOTOS), "utf-8"),
);
const NISSAN = CAR;
const MITSUBISHI: Car = {
  ...CAR,
  id: 2,
  brand: "Mitsubishi",
  model: "Outlander",
  price_pln: 74900,
  photo: { ...CAR.photo!, url: "/photos/mitsubishi-outlander.jpg" },
};
const KIA: Car = {
  ...CAR,
  id: 3,
  brand: "Kia",
  model: "Sportage",
  price_pln: 62000,
  photo: { ...CAR.photo!, url: "/photos/kia-sportage.jpg" },
};
const CARS = [NISSAN, MITSUBISHI, KIA];
const agent = (id: string, text: string): Caption => ({ id, speaker: "agent", text });
const client = (id: string, text: string): Caption => ({ id, speaker: "client", text });
const TALK = [
  agent("1", "Dzień dobry, tu asystent AI salonu samochodowego. Jakiego auta Państwo szukają?"),
  client("2", "Szukam SUV-a do 80 tysięcy."),
  agent("3", "Nissan Qashqai z 2015 roku kosztuje 52 000 zł. Mitsubishi Outlander kosztuje 74 900 zł."),
];
const LONG = "Ten samochód ma klimatyzację dwustrefową, czujniki parkowania i dach panoramiczny. ".repeat(12);

/** Każdy test sprawdza też, że konsola jest czysta i nic nie idzie do internetu. */
const test = base.extend<{ show: (view: Partial<ConversationView>) => Promise<void> }>({
  show: [async ({ page, baseURL }, runTest) => {
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => {
      // Brak sesji panelu przeglądarka sama wpisuje do konsoli jako błąd.
      if (message.text().includes("status of 401")) return;
      if (["error", "warning"].includes(message.type())) problems.push(message.text());
    });
    await page.route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith(baseURL!) || url.startsWith("data:")) return route.fallback();
      problems.push(`Połączenie na zewnątrz: ${url}`);
      return route.abort();
    });
    await page.route("**/photos/*", async (route) => {
      const name = new URL(route.request().url()).pathname.split("/").at(-1)!;
      await route.fulfill({ contentType: "image/jpeg", body: await readFile(new URL(name, PHOTOS)) });
    });
    await page.goto("/e2e/");
    await page.evaluate(() => document.fonts.ready);
    await runTest((view) => page.evaluate((change) => window.conversation.show(change), view));
    expect(problems).toEqual([]);
  }, { auto: true }],
});

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const card = (page: Page, name: string) => page.getByRole("article", { name });
const isPortrait = () => test.info().project.name === "telefon w pionie";

async function expectGoodScreen(page: Page) {
  await expect(page.getByText("Rozmawiasz z asystentem AI")).toBeInViewport({ ratio: 1 });
  // Rozmiary i kontrast liczą się dopiero po animacji wejścia.
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((animation) => animation.effect?.getComputedTiming().iterations === 1)
        .map((animation) => animation.finished.catch(() => {})),
    ),
  );
  const layout = await page.evaluate(() => {
    const cards = document.querySelector(".cards");
    const wide = [document.documentElement, ...document.querySelectorAll("*")].filter((element) => {
      const { overflowX } = getComputedStyle(element);
      const scrolls = element === document.documentElement || overflowX === "auto" || overflowX === "scroll";
      return scrolls && element !== cards && element.scrollWidth > element.clientWidth;
    });
    const small = [...document.querySelectorAll("button")].filter((element) => {
      const { width, height } = element.getBoundingClientRect();
      return width < 44 || height < 44;
    });
    return {
      wide: wide.map((element) => element.className),
      small: small.map((element) => element.textContent),
      cardsScrollSideways: cards ? cards.scrollWidth > cards.clientWidth : false,
      pageScrolls: document.documentElement.scrollHeight > window.innerHeight,
    };
  });
  expect(layout).toMatchObject({ wide: [], small: [], pageScrolls: false });
  if (!isPortrait()) expect(layout.cardsScrollSideways).toBe(false);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(({ id, nodes }) => [id, nodes.map(({ html }) => html)])).toEqual([]);
}

const STATES: [ConversationState, string[], string][] = [
  ["start", ["Opowiedz, jakiego auta szukasz", "„Małe auto do miasta z automatem”"], "Zacznij rozmowę"],
  ["connecting", ["Łączę", "Zezwól na mikrofon, jeśli przeglądarka o to zapyta."], "Zakończ"],
  ["listening", ["Słucham"], "Mikrofon"],
  ["muted", ["Mikrofon wyłączony", "Włącz go, żeby asystent Cię słyszał."], "Mikrofon"],
  ["thinking", ["Sprawdzam auta"], "Mikrofon"],
  ["speaking", ["Mówię", "Możesz przerwać w każdej chwili."], "Mikrofon"],
  ["denied", ["Brak zgody na mikrofon", "Bez mikrofonu asystent Cię nie usłyszy."], "Spróbuj ponownie"],
  ["error", ["Połączenie przerwane", "Sprawdź internet i połącz się ponownie."], "Połącz ponownie"],
  ["ended", ["Rozmowa zakończona", "Dziękujemy za rozmowę."], "Zacznij nową rozmowę"],
];

for (const [state, texts, main] of STATES) {
  test(`stan ${state} przed pierwszym autem`, async ({ page, show }) => {
    await show({ state, muted: state === "muted" });
    for (const text of texts) {
      await expect(page.locator(":not([role=status])").getByText(text).last()).toBeInViewport();
    }
    await button(page, main).scrollIntoViewIfNeeded();
    await expect(button(page, main)).toBeInViewport({ ratio: 1 });
    await expectGoodScreen(page);
  });

  if (state === "start") continue;
  test(`stan ${state} z autami i napisami`, async ({ page, show }) => {
    await show({ state, muted: state === "muted", cars: CARS, captions: TALK });
    await expect(page.locator(".voice, .notice").getByText(texts[0]!)).toBeInViewport({ ratio: 1 });
    await expect(button(page, main)).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("article")).toHaveCount(3);
    const book = page.getByRole("button", { name: /^Umów jazdę: / });
    await expect(book).toHaveCount(["denied", "error", "ended"].includes(state) ? 0 : 3);
    if (state === "connecting") await expect(book.first()).toBeDisabled();
    await expectGoodScreen(page);
  });
}

test("koniec z powodu limitu czasu ma wyjaśnienie", async ({ page, show }) => {
  await show({ state: "ended", endReason: "time_limit", cars: CARS, captions: TALK });
  const notice = page.locator(".notice");
  await expect(notice.getByText("Rozmowa zakończona")).toBeInViewport({ ratio: 1 });
  await expect(notice.getByText("Jedna rozmowa może trwać najwyżej 15 minut.")).toBeInViewport({ ratio: 1 });
  await expect(button(page, "Zacznij nową rozmowę")).toBeInViewport({ ratio: 1 });
  await expectGoodScreen(page);
});

const { phone: _, ...DRIVE_FIELDS } = DRIVE;
const SAVED: Details = { ...DRIVE_FIELDS, state: "saved" };
const { phone: __, ...CONTACT_FIELDS } = CONTACT;
// Najdłuższa sprawa, jaką przepuszcza agent, ma 120 znaków.
const MATTER = "rozmowa o kredycie na Nissana Qashqai i o zostawieniu w rozliczeniu obecnego auta, które ma już ponad dziesięć lat";
const LONG_CONTACT = { ...CONTACT, matter: MATTER };
const SAVED_CONTACT: Details = { ...CONTACT_FIELDS, matter: MATTER, state: "saved" };
const SUMMARY = agent(
  "4",
  "Podsumowuję: Nissan Qashqai, w poniedziałek 4 stycznia o 10:00, imię Anna, numer telefonu 601 234 045. Czy wszystko się zgadza?",
);
const TERM = "W poniedziałek 4 stycznia o 10:00";
const ALL_DETAILS: [string, Details, ConversationState, string, string][] = [
  ["jazda do sprawdzenia", DRIVE, "listening", "Sprawdź dane", "Mikrofon"],
  ["jazda umówiona", SAVED, "speaking", "Jazda umówiona", "Mikrofon"],
  ["jazda umówiona po końcu rozmowy", SAVED, "ended", "Jazda umówiona", "Zacznij nową rozmowę"],
  ["krótka prośba do sprawdzenia", CONTACT, "listening", "Sprawdź prośbę", "Mikrofon"],
  ["długa prośba do sprawdzenia", LONG_CONTACT, "listening", "Sprawdź prośbę", "Mikrofon"],
  ["prośba zapisana", SAVED_CONTACT, "speaking", "Prośba zapisana", "Mikrofon"],
  ["prośba zapisana po końcu rozmowy", SAVED_CONTACT, "ended", "Prośba zapisana", "Zacznij nową rozmowę"],
];

for (const [name, details, state, title, main] of ALL_DETAILS) {
  test(`${name} nie zasłania aut ani przycisków`, async ({ page, show }) => {
    await show({ state: "listening", cars: CARS, captions: [...TALK, SUMMARY], details: DRIVE });
    await show({ state, details });
    const summary = page.getByRole("region", { name: title });
    await expect(summary).toBeInViewport({ ratio: 1 });
    await expect(summary.getByText(details.kind === "drive" ? TERM : details.matter)).toBeInViewport({ ratio: 1 });
    const phone = page.getByText(/601\s234\s045/);
    if (details.state === "to_confirm") await expect(summary.locator(phone)).toBeInViewport({ ratio: 1 });
    else await expect(phone).toHaveCount(0);
    await expect(button(page, main)).toBeInViewport({ ratio: 1 });
    const nissan = card(page, "Nissan Qashqai");
    await expect(nissan.getByText("52 000 zł")).toBeInViewport({ ratio: 0.999 });
    if (state !== "ended") {
      await expect(button(page, "Zakończ")).toBeInViewport({ ratio: 1 });
      const book = nissan.getByRole("button");
      await book.scrollIntoViewIfNeeded();
      // Przewijanie zaokrągla położenie, więc brzeg może wystawać o ułamek piksela.
      await expect(book).toBeInViewport({ ratio: 0.98 });
      await book.click();
      expect(await page.evaluate(() => window.conversation.booked)).toEqual([NISSAN.id]);
    }
    await expectGoodScreen(page);
    await page.mouse.move(0, 0);
    await page.screenshot({ path: test.info().outputPath("ekran.png") });
  });
}

test("niedziałający mikrofon i zablokowany dźwięk", async ({ page, show }) => {
  await show({ state: "denied", microphoneFailed: true });
  await expect(page.getByRole("heading", { name: "Mikrofon nie działa" })).toBeInViewport();
  await expectGoodScreen(page);

  await show({ state: "speaking", audioBlocked: true, cars: CARS, captions: TALK });
  await expect(button(page, "Włącz dźwięk")).toBeInViewport({ ratio: 1 });
  await expect(button(page, "Zakończ")).toBeInViewport({ ratio: 1 });
  await expectGoodScreen(page);
});

for (const count of [1, 2, 3]) {
  test(`karty: ${count}`, async ({ page, show }) => {
    await show({ state: "listening", cars: CARS.slice(0, count) });
    await expect(page.getByText("zdjęcie poglądowe", { exact: true })).toHaveCount(count);
    await expect(card(page, "Nissan Qashqai").getByText("52 000 zł")).toBeInViewport();
    const tops = await page
      .getByRole("article")
      .evaluateAll((cards) => new Set(cards.map((element) => (element as HTMLElement).offsetTop)).size);
    // Na komputerze trzy obok siebie, na telefonie w pionie jeden rząd do przesuwania.
    if (test.info().project.name !== "telefon w poziomie") expect(tops).toBe(1);
    await expectGoodScreen(page);
  });
}

test("karty wchodzą po kolei, gdy agent mówi o autach, i nie przesuwają poprzednich", async ({ page, show }) => {
  const dearer: Car = { ...CAR, id: 4, brand: "Volkswagen", model: "Passat", price_pln: 81897, photo: null };
  await show({ state: "thinking" });
  await page.evaluate((cars) => window.conversation.find(cars), [...CARS, dearer]);
  await expect(page.getByRole("article")).toHaveCount(0);
  const place = () =>
    card(page, "Nissan Qashqai").evaluate(({ offsetLeft, offsetTop, offsetWidth }: HTMLElement) => [
      offsetLeft,
      offsetTop,
      offsetWidth,
    ]);

  let text = "";
  let first: number[] | null = null;
  for (const [index, { brand, model }] of [...CARS, dearer].entries()) {
    text += `${brand} ${model} to dobre auto. `;
    await show({ state: "speaking", captions: [agent("1", text)] });
    await expect(page.getByRole("article")).toHaveCount(index + 1);
    await expect(card(page, model).getByText("Teraz omawiane")).toBeInViewport({ ratio: 0.999 });
    first ??= await place();
    expect(await place()).toEqual(first);
  }
  await expectGoodScreen(page);
});

const OTHERS: Car[] = [
  ["Audi", "A3", "audi-a3"],
  ["Mercedes-Benz", "Klasa S", "mercedes-benz-klasa-s"],
  ["Volkswagen", "Passat", "volkswagen-passat"],
  ["Opel", "Insignia", "opel-insignia"],
  ["Hyundai", "Tucson", "hyundai-tucson"],
  ["BMW", "i3", "bmw-i3"],
].map(([brand, model, file], index) => ({
  ...CAR,
  id: 11 + index,
  brand: brand!,
  model: model!,
  price_pln: 48000 + index * 3400,
  photo: { ...CAR.photo!, url: `/photos/${file}.jpg` },
}));
const AUDI = OTHERS[0]!;
const list = (page: Page) => page.getByRole("region", { name: "Posiadamy również:" });
const scrollTop = (page: Page) => page.locator(".results").evaluate((results) => results.scrollTop);
const showList = async (page: Page) => {
  await list(page).getByRole("listitem").last().scrollIntoViewIfNeeded();
  await expect.poll(() => scrollTop(page)).toBeGreaterThan(0);
};

/** Agent odpowiada na przycisk albo pytanie o auto z listy: daje mu kartę i mówi o nim. */
const answer = async (page: Page, cars: Car[], others: Car[], ...captions: Caption[]) => {
  await page.evaluate(([one, other]) => window.conversation.find(one!, other), [cars, others]);
  await page.evaluate((change) => window.conversation.show(change), { state: "speaking" as const, captions });
};

for (const count of [0, 1, 6]) {
  test(`lista innych aut: ${count}`, async ({ page, show }) => {
    await show({ state: "listening", cars: CARS, others: OTHERS.slice(0, count), captions: TALK });
    await expect(list(page)).toHaveCount(count ? 1 : 0);
    await expectGoodScreen(page);
    if (!count) return;
    const items = list(page).getByRole("listitem");
    await expect(items).toHaveCount(count);
    await items.last().scrollIntoViewIfNeeded();
    const image = items.last().getByRole("img");
    await expect(image).toBeVisible();
    // Lista zostaje pod kartami, a rozmowa i informacja o AI na swoim miejscu.
    await expect(button(page, "Zakończ")).toBeInViewport({ ratio: 1 });
    await expectGoodScreen(page);
    const columns = await items.evaluateAll((all) => new Set(all.map((item) => (item as HTMLElement).offsetLeft)).size);
    expect(columns).toBe(test.info().project.name === "komputer" && count > 1 ? 2 : 1);
    await page.mouse.move(0, 0);
    await page.screenshot({ path: test.info().outputPath("lista.png") });
  });
}

test("lista pojawia się po ostatniej karcie i niczego nie przesuwa", async ({ page, show }) => {
  await show({ state: "thinking" });
  await page.evaluate(([cars, others]) => window.conversation.find(cars!, others), [CARS, OTHERS]);
  await show({ state: "speaking", captions: [agent("1", "Nissan Qashqai i Mitsubishi Outlander")] });
  await expect(page.getByRole("article")).toHaveCount(2);
  await expect(list(page)).toHaveCount(0);
  const book = button(page, "Umów jazdę: Nissan Qashqai");
  await book.focus();
  const place = () =>
    card(page, "Nissan Qashqai").evaluate(({ offsetLeft, offsetTop, offsetWidth, offsetHeight }: HTMLElement) => [
      offsetLeft,
      offsetTop,
      offsetWidth,
      offsetHeight,
    ]);
  const before = await place();
  await show({ captions: [agent("1", "Nissan Qashqai i Mitsubishi Outlander, a także Kia Sportage")] });
  await expect(list(page).getByRole("listitem")).toHaveCount(6);
  await expect(card(page, "Kia Sportage").getByText("Teraz omawiane")).toBeInViewport({ ratio: 0.999 });
  expect(await place()).toEqual(before);
  await expect(book).toBeFocused();
});

test("kolejne zdania agenta nie zabierają klientowi listy, a nowy wynik wraca do kart", async ({ page, show }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await show({ state: "speaking", cars: CARS, others: OTHERS, captions: [agent("1", "Nissan Qashqai")] });
  await showList(page);
  const top = await scrollTop(page);
  await show({ captions: [agent("1", "Nissan Qashqai jest tańszy niż Mitsubishi Outlander")] });
  await expect(card(page, "Mitsubishi").getByText("Teraz omawiane")).toHaveCount(1);
  expect(await scrollTop(page)).toBe(top);
  await show({ state: "listening" });
  expect(await scrollTop(page)).toBe(top);
  // Bez przycisków lista jest niższa, ale klient dalej widzi to samo auto.
  await show({ state: "ended" });
  await expect(list(page).getByRole("listitem").last()).toBeInViewport({ ratio: 0.99 });

  await show({ state: "speaking" });
  await answer(page, OTHERS.slice(1, 3), CARS, agent("1", "Nissan Qashqai"), agent("2", "Mercedes Klasa S"));
  await expect(card(page, "Mercedes").getByText("Teraz omawiane")).toBeInViewport({ ratio: 0.999 });
});

for (const name of ["Zapytaj", "Umów jazdę"]) {
  test(`„${name}” na liście przenosi do karty auta, także z klawiatury`, async ({ page, show }) => {
    await show({ state: "listening", cars: CARS, others: OTHERS, captions: TALK });
    await showList(page);
    await button(page, `${name}: Audi A3`).focus();
    await page.keyboard.press("Enter");
    expect(await page.evaluate(() => [window.conversation.asked, window.conversation.booked])).toEqual(
      name === "Zapytaj" ? [[AUDI.id], []] : [[], [AUDI.id]],
    );

    await answer(page, [...CARS, AUDI], OTHERS.slice(1), ...TALK, agent("4", "Audi A3 kosztuje 48 000 zł."));
    await expect(page.getByRole("article")).toHaveCount(4);
    await expect(list(page).getByRole("listitem")).toHaveCount(5);
    await expect(card(page, "Audi A3").getByText("Teraz omawiane")).toBeInViewport({ ratio: 0.99 });
    await expect(button(page, "Umów jazdę: Audi A3")).toBeFocused();
    await expectGoodScreen(page);
  });
}

test("lista bez zdjęć działa bez przycisków i przy ograniczonym ruchu", async ({ page, show }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/photos/zepsute.jpg", (route) => route.fulfill({ contentType: "image/jpeg", body: "x" }));
  const others = [{ ...AUDI, photo: null }, { ...OTHERS[1]!, photo: { ...AUDI.photo!, url: "/photos/zepsute.jpg" } }];
  await show({ state: "ended", cars: [{ ...NISSAN, photo: null }], others });
  await list(page).getByRole("listitem").last().scrollIntoViewIfNeeded();
  await expect(list(page).getByText("Brak zdjęcia")).toHaveCount(2);
  await expect(page.getByRole("link")).toHaveCount(0);
  await expect(list(page).getByRole("button")).toHaveCount(0);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  await expectGoodScreen(page);
  // Bez przycisków i linków strzałka nadal dowozi do końca listy.
  await page.locator(".results").evaluate((results) => results.scrollTo(0, 0));
  await page.getByRole("group", { name: "Karty" }).focus();
  await page.keyboard.press("End");
  await expect(list(page).getByRole("listitem").last()).toBeInViewport({ ratio: 0.99 });
});

test("brak zdjęcia i zepsuty plik wyglądają tak samo", async ({ page, show }) => {
  await page.route("**/photos/zepsute.jpg", (route) => route.fulfill({ contentType: "image/jpeg", body: "x" }));
  const broken = { ...KIA, photo: { ...KIA.photo!, url: "/photos/zepsute.jpg" } };
  await show({ state: "listening", cars: [{ ...NISSAN, photo: null }, broken] });
  await expect(page.getByText("Brak zdjęcia")).toHaveCount(2);
  await expect(page.getByRole("link")).toHaveCount(0);
  // Rozmiar w układzie strony, bo animacja wejścia chwilowo zmniejsza kartę.
  const heights = await page
    .locator(".car-photo")
    .evaluateAll((photos) => photos.map((element) => (element as HTMLElement).offsetHeight));
  expect(heights[0]).toBe(heights[1]);
  await expectGoodScreen(page);
});

test("każde zdjęcie z listy wczytuje się na karcie", async ({ page, show }) => {
  const cars = PHOTO_LIST.map(({ file, car_id }) => ({
    ...CAR,
    id: car_id,
    photo: { ...CAR.photo!, url: `/${file}` },
  }));
  expect(cars.length).toBeGreaterThan(0);
  for (let start = 0; start < cars.length; start += 5) {
    const part = cars.slice(start, start + 5);
    await show({ state: "listening", cars: part });
    for (const { photo } of part) {
      const image = page.locator(`img[src="${photo.url}"]`);
      await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0);
    }
  }
  await expect(page.getByText("Brak zdjęcia")).toHaveCount(0);
});

test("wczytywane zdjęcie nie zmienia rozmiaru karty", async ({ page, show }) => {
  let load = () => {};
  const waiting = new Promise<void>((resolve) => (load = resolve));
  await page.route("**/photos/*", async (route) => {
    await waiting;
    await route.fallback();
  });
  await show({ state: "listening", cars: [NISSAN] });
  await expect(page.getByText("Wczytuję auto")).toBeVisible();
  const before = await card(page, "Nissan Qashqai").evaluate((element) => element.clientHeight);
  load();
  await expect(page.getByText("zdjęcie poglądowe", { exact: true })).toBeVisible();
  expect(await card(page, "Nissan Qashqai").evaluate((element) => element.clientHeight)).toBe(before);
});

test("lista kart idzie za autem, o którym mówi agent", async ({ page, show }) => {
  await show({ state: "speaking", cars: CARS });
  await expect(page.getByText("Teraz omawiane")).toHaveCount(0);
  await show({ captions: [agent("1", "Kia Sportage")] });
  // Powiększona karta ma ułamkowe wymiary, więc widoczny w całości napis daje 0,9999999.
  await expect(card(page, "Kia Sportage").getByText("Teraz omawiane")).toBeInViewport({ ratio: 0.999 });
  await show({ captions: [agent("1", "Kia Sportage jest droższa niż Nissan Qashqai")] });
  await expect(card(page, "Nissan Qashqai").getByText("Teraz omawiane")).toBeInViewport({ ratio: 0.999 });
  await expect(page.getByText("Teraz omawiane")).toHaveCount(1);

  // Karta wysuwa się do przodu w całości, a pozostałe zostają na ekranie i się cofają.
  const box = async (name: string) => (await card(page, name).boundingBox())!;
  await expect
    .poll(async () => (await box("Nissan Qashqai")).width / (await box("Kia Sportage")).width)
    .toBeGreaterThan(1.08);
  await expectGoodScreen(page);
  const list = (await page.locator(".cards").boundingBox())!;
  expect((await box("Nissan Qashqai")).y).toBeGreaterThanOrEqual(list.y);
  expect((await box("Nissan Qashqai")).x).toBeGreaterThanOrEqual(list.x);
  await expect(page.getByRole("article")).toHaveCount(3);
});

test("długa wypowiedź idzie za głosem i czeka, gdy klient ją przewinie", async ({ page, show }) => {
  const transcript = page.getByRole("list", { name: "Napisy rozmowy" });
  const fromEnd = () => transcript.evaluate((list) => list.scrollHeight - list.scrollTop - list.clientHeight);
  await show({ state: "speaking", cars: CARS, captions: [agent("1", LONG)] });
  expect(await fromEnd()).toBeLessThan(2);
  await show({ captions: [agent("1", LONG + LONG)] });
  expect(await fromEnd()).toBeLessThan(2);
  await expectGoodScreen(page);

  await transcript.focus();
  await page.keyboard.press("Home");
  await expect.poll(() => transcript.evaluate((list) => list.scrollTop)).toBe(0);
  await show({ captions: [agent("1", LONG + LONG + LONG)] });
  expect(await transcript.evaluate((list) => list.scrollTop)).toBe(0);
  await show({ captions: [agent("1", LONG), agent("2", LONG)] });
  expect(await fromEnd()).toBeLessThan(2);
});

test("wyłączone napisy znikają, a przyciski zostają na miejscu", async ({ page, show }) => {
  await show({ state: "speaking", cars: CARS, captions: TALK });
  const before = await button(page, "Napisy").boundingBox();
  await button(page, "Napisy").click();
  await expect(page.getByRole("list", { name: "Napisy rozmowy" })).toBeHidden();
  expect(await button(page, "Napisy").boundingBox()).toEqual(before);
});

test("klawisz Tab idzie tak, jak wygląda ekran", async ({ page, show }) => {
  await show({ state: "listening", cars: [NISSAN], others: [AUDI], captions: TALK });
  await expect(page.getByRole("link")).toHaveCount(4);
  const talk = ["Napisy rozmowy", "Mikrofon", "Napisy", "Zakończ"];
  const car = [
    ...["Umów jazdę: Nissan Qashqai", "Jan Testowy", "CC BY 2.0"],
    ...["Zapytaj: Audi A3", "Umów jazdę: Audi A3", "Jan Testowy", "CC BY 2.0"],
  ];
  const visited: (string | null)[] = [];
  for (let step = 0; step < 11; step += 1) {
    await page.keyboard.press("Tab");
    visited.push(
      await page.evaluate(() => {
        const element = document.activeElement!;
        return element.getAttribute("aria-label") ?? element.textContent;
      }),
    );
  }
  expect(visited).toEqual(isPortrait() ? [...car, ...talk] : [...talk, ...car]);

  // Zaznaczony link ma widoczną ramkę.
  await page.getByRole("link").first().focus();
  await expect(page.getByRole("link").first()).toHaveCSS("outline-width", "3px");
});

test("zaznaczenie przechodzi na główny przycisk nowego stanu", async ({ page, show }) => {
  await button(page, "Zacznij rozmowę").focus();
  await page.keyboard.press("Enter");
  await expect(button(page, "Mikrofon")).toBeFocused();
  await show({ state: "listening", audioBlocked: true });
  await expect(button(page, "Mikrofon")).toBeFocused();
  await button(page, "Włącz dźwięk").focus();
  await page.keyboard.press("Enter");
  await expect(button(page, "Mikrofon")).toBeFocused();
  await button(page, "Zakończ").focus();
  await page.keyboard.press("Enter");
  await expect(button(page, "Zacznij nową rozmowę")).toBeFocused();
});

test("obrócenie telefonu zmienia układ i zostawia zaznaczenie", async ({ page, show }) => {
  await show({ state: "listening", cars: CARS, captions: TALK });
  await button(page, "Mikrofon").focus();
  const { width, height } = page.viewportSize()!;
  await page.setViewportSize(isPortrait() ? { width: height, height: width } : { width: 390, height: 844 });
  await expect(button(page, "Mikrofon")).toBeFocused();
  const [cards, talk] = await Promise.all([
    page.locator(".results").boundingBox(),
    page.locator(".panel").boundingBox(),
  ]);
  if (isPortrait()) expect(cards!.x).toBeGreaterThan(talk!.x);
  else expect(cards!.y).toBeLessThan(talk!.y);
});

test("przy ograniczonym ruchu nic się nie animuje", async ({ page, show }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await show({ state: "speaking", cars: CARS, captions: TALK });
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
});

test("czytnik ekranu ma jedno miejsce z ogłoszeniami", async ({ page, show }) => {
  await show({ state: "error", cars: CARS, captions: TALK, details: SAVED });
  await expect(page.locator("[aria-live], [role=status], [role=alert]")).toHaveCount(1);
  await expect(page.getByRole("status")).toHaveText(
    "Połączenie przerwane. Sprawdź internet i połącz się ponownie. " +
      "Jazda umówiona. Nissan Qashqai, W poniedziałek 4 stycznia o 10:00, Anna.",
  );
});

const showAccess = (page: Page, view: Partial<AccessView>) =>
  page.evaluate((change) => window.access.show(change), view);

const REFUSALS: [AccessState, string, string | null][] = [
  ["missing", "Potrzebny jest link", null],
  ["invalid", "Ten link nie działa", null],
  ["expired", "Link stracił ważność", null],
  ["used_up", "Rozmowy są wykorzystane", null],
  ["busy", "Link jest chwilowo zajęty", "Sprawdź ponownie"],
  ["offline", "Brak połączenia z serwerem", "Spróbuj ponownie"],
];

for (const [state, title, action] of REFUSALS) {
  test(`odmowa ${state} przed rozmową`, async ({ page }) => {
    await showAccess(page, { state, remaining: null });
    await expect(page.locator(".notice").getByText(title)).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("status")).toContainText(title);
    await expect(page.getByRole("button")).toHaveCount(action ? 1 : 0);
    if (action) await expect(button(page, action)).toBeInViewport({ ratio: 1 });
    await expectGoodScreen(page);
  });
}

test("po ostatniej rozmowie nie ma przycisku nowej", async ({ page, show }) => {
  await show({ state: "ended", cars: CARS, captions: TALK });
  await showAccess(page, { state: "used_up", remaining: 0 });
  await expect(page.getByRole("button", { name: /rozmowę/ })).toHaveCount(0);
  await expect(page.getByRole("article")).toHaveCount(3);
  await expectGoodScreen(page);
});

test("prawdziwa strona sprawdza kod z adresu", async ({ page }) => {
  const codes: unknown[] = [];
  await page.route("**/api/link", (route) => {
    codes.push(route.request().postDataJSON());
    return route.fulfill({ json: { state: "active", remaining: 3 } });
  });
  await page.goto("/#kod=zmyslony-kod-do-testu1");
  await expect(button(page, "Zacznij rozmowę")).toBeInViewport({ ratio: 1 });
  await expect(page.getByText("Z tego linku zostały 3 rozmowy.")).toBeInViewport({ ratio: 1 });
  expect(codes).toContainEqual({ code: "zmyslony-kod-do-testu1" });
  await expect(page).toHaveURL(/#kod=zmyslony-kod-do-testu1$/);
  await expectGoodScreen(page);
});

test("prawdziwa strona bez kodu prosi o link", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".notice").getByText("Potrzebny jest link")).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole("button")).toHaveCount(0);
  await expectGoodScreen(page);
});

test("rozmowa próbna działa po zalogowaniu", async ({ page }) => {
  await page.route("**/api/staff/session", (route) => route.fulfill({ status: 204 }));
  await page.goto("/#proba");
  await expect(button(page, "Zacznij rozmowę")).toBeInViewport({ ratio: 1 });
  await expect(page.getByText("Rozmowa próbna. Nie zużywa żadnego linku.")).toBeInViewport({ ratio: 1 });
  await expectGoodScreen(page);
});

test("rozmowa próbna bez sesji odsyła do logowania", async ({ page }) => {
  await page.route("**/api/staff/**", (route) => route.fulfill({ status: 401, json: { detail: "" } }));
  await page.goto("/#proba");
  await expect(page).toHaveURL(/\/panel\/$/);
  await expect(page.getByLabel("PIN")).toBeVisible();
});
