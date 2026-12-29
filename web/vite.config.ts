import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const server = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": server, "/photos": server },
    // Raport czyta wynik testu, który leży poza folderem strony.
    fs: { allow: [".", "../docs/raport-zaufanie"] },
  },
  build: { rolldownOptions: { input: ["index.html", "panel/index.html", "raport/index.html"] } },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: "src/testSetup.ts",
  },
});
