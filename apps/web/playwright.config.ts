import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  use: { baseURL: "http://127.0.0.1:3100", browserName: "chromium", launchOptions: process.platform === "win32" ? { executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" } : {} },
  webServer: process.env.PLAYWRIGHT_EXTERNAL_SERVER ? undefined : { command: 'node node_modules/next/dist/bin/next dev --hostname 127.0.0.1 --port 3100', url: "http://127.0.0.1:3100", reuseExistingServer: false, timeout: 120000 },
});
