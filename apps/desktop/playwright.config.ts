import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e", workers: 1, timeout: 60000, reporter: "list",
  use: { baseURL: "http://127.0.0.1:1420", trace: "off", actionTimeout: 10000 },
  webServer: { command: "npm run dev", url: "http://127.0.0.1:1420", reuseExistingServer: false },
});
