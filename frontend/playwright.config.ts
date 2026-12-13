import { defineConfig } from "@playwright/test";

// Runs against servers you already have up, using the demo account:
//   python -m app.scripts.seed_demo   (in backend/, resets the demo data)
//   npm run build && npm start        (the offline test needs the production service worker)
export default defineConfig({
  testDir: "e2e",
  workers: 1, // the tests share one account
  timeout: 30_000,
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:3000",
    channel: "chrome",
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
    screenshot: "only-on-failure",
  },
});
