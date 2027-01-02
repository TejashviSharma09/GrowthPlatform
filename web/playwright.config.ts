import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e", fullyParallel: true, forbidOnly: true, retries: 0,
  reporter: "list", use: { baseURL: "http://127.0.0.1:3000", trace: "off", screenshot: "off",
    video: "off", launchOptions: { executablePath: process.env.PHASE8_CHROMIUM || undefined } },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"], reducedMotion: "reduce" } },
  ],
  webServer: { command: "npm run start", url: "http://127.0.0.1:3000", reuseExistingServer: false, timeout: 60000 },
});
