import { defineConfig } from "@playwright/test";

const url = "http://127.0.0.1:5174";
const ci = Boolean(process.env.CI);

/** Ekran z rozmową testową: bez mikrofonu, kluczy i internetu. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: ci,
  reporter: "list",
  use: { baseURL: url, locale: "pl-PL", trace: "retain-on-failure" },
  webServer: {
    command: "npm run dev -- --port 5174",
    url: `${url}/e2e/`,
    reuseExistingServer: !ci,
  },
  projects: [
    { name: "komputer", use: { viewport: { width: 1440, height: 900 } } },
    {
      name: "telefon w pionie",
      use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
    },
    {
      name: "telefon w poziomie",
      use: { viewport: { width: 844, height: 390 }, isMobile: true, hasTouch: true },
    },
  ],
});
