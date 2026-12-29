import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/raport/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Czy tej rozmowie można zaufać?");
});

test("werdykt widać od razu, a strona nie przewija się w bok", async ({ page }) => {
  await expect(page.getByText("Jeszcze nie w pełni.")).toBeInViewport();
  const sideways = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(sideways).toBe(0);
});

test("wykresy mieszczą się w swoich kartach, a słupek ma długość wyniku", async ({ page }) => {
  const outside = await page
    .locator(".chart__value, .chart__label, .chart__plot")
    .evaluateAll((all) => all.filter((one) => one.getBoundingClientRect().right > window.innerWidth).length);
  expect(outside).toBe(0);

  const row = page.getByRole("figure", { name: "Poprawne rozmowy", exact: true }).locator(".chart__row").first();
  const plot = await row.locator("svg").boundingBox();
  const bar = await row.locator(".chart__bar").first().boundingBox();
  const shown = Number.parseFloat((await row.locator("strong").innerText()).replace(",", "."));
  expect((100 * (bar?.width ?? 0)) / (plot?.width ?? 1)).toBeCloseTo(shown, 0);
});

test("tabelę i opis metody otwiera klawiatura", async ({ page }) => {
  for (const name of ["Pokaż liczby w tabeli", "Jak powstał wynik"]) {
    const button = page.locator("summary", { hasText: name });
    await button.focus();
    await page.keyboard.press("Enter");
    await expect(button.locator("..")).toHaveAttribute("open", "");
  }
  await expect(page.getByRole("table", { name: "Poprawne rozmowy obecnego agenta według tematu" })).toBeVisible();
});

test("raport nie ma błędów dostępności", async ({ page }) => {
  for (const summary of await page.locator("summary").all()) await summary.click();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(({ id, nodes }) => `${id}: ${nodes[0]?.html}`)).toEqual([]);
});

test("raport działa bez logowania i bez serwera", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(new URL(request.url()).pathname));
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(asked.filter((path) => path.startsWith("/api"))).toEqual([]);
});
