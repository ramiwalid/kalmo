import { expect, test, type Page } from "@playwright/test";

const left = async (page: Page) =>
  Number(
    (await page.getByRole("img", { name: /calories/ }).getAttribute("aria-label"))!
      .match(/([\d,]+) of/)![1]
      .replace(",", ""),
  );

test.beforeEach(async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("demo@example.com");
  await page.getByLabel("Password", { exact: true }).fill("demo-password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Rolling week")).toBeVisible();
});

test("search, log, edit, delete and undo", async ({ page }) => {
  const before = await left(page);
  await page.getByRole("button", { name: "Log food" }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByRole("button", { name: "Search" }).click();
  await sheet.getByLabel("Search foods").fill("avocado");
  await sheet
    .getByRole("button", { name: /^Avocados, raw/ })
    .first()
    .click();
  await sheet.getByLabel("Unit").selectOption("-1");
  await sheet.getByLabel("Amount").fill("100");
  await sheet.getByRole("button", { name: "Log 100 g" }).click();
  // The sheet stays open for the next food, with a running total.
  await expect(sheet.getByText("1 item added")).toBeVisible();
  await sheet.getByRole("button", { name: "Done" }).click();
  await expect(sheet).toBeHidden();
  await expect.poll(() => left(page)).toBe(before + 160);

  await page.getByRole("button", { name: /Avocados.*100 g/ }).click();
  await page.getByRole("dialog").getByLabel("Amount").fill("200");
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect.poll(() => left(page)).toBe(before + 320);

  await page.getByRole("button", { name: /Avocados.*200 g/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect.poll(() => left(page)).toBe(before);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect.poll(() => left(page)).toBe(before + 320);

  await page.waitForLoadState("networkidle");
  await page.reload();
  await expect.poll(() => left(page)).toBe(before + 320); // it reached the server
});

test("describing a meal asks about a big unknown, then logs it", async ({ page }) => {
  const before = await left(page);
  await page.goto("/log");
  await page.getByLabel("What did you eat?").fill("8 oz chicken breast and a banana");
  await page.getByRole("button", { name: "Send" }).click();
  const options = page.getByRole("group", { name: /\?$/ }).getByRole("button");
  await expect(options.first()).toBeVisible({ timeout: 25_000 }); // a live Claude reply takes seconds
  await options.first().click();
  await expect(options).toHaveCount(0);
  const log = page.getByRole("button", { name: /^Log [\d,]+ kcal$/ });
  const kcal = Number((await log.textContent())!.replace(/\D/g, ""));
  await log.click();
  await expect(page.getByText("Logged 2 items")).toBeVisible();
  await page.getByRole("link", { name: "Today" }).click();
  await expect.poll(async () => Math.abs((await left(page)) - before - kcal)).toBeLessThanOrEqual(2);
});

test("offline: the app opens, a meal logged offline survives a restart and syncs", async ({
  page,
  context,
}) => {
  await page.evaluate(() => navigator.serviceWorker.ready);
  await page.reload(); // now controlled by the worker
  await expect(page.getByText("Rolling week")).toBeVisible();
  await page.waitForTimeout(1500); // let the cache reach IndexedDB
  const before = await left(page);

  await context.setOffline(true);
  await page.getByRole("button", { name: "Log food" }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByRole("button", { name: "Quick" }).click();
  await sheet.getByLabel("Calories").fill("321");
  await sheet.getByRole("button", { name: "Log 321 kcal" }).click();
  await sheet.getByRole("button", { name: "Done" }).click();
  await expect.poll(() => left(page)).toBe(before + 321);
  await expect(page.getByText(/Offline\. 1 change/)).toBeVisible();

  await page.waitForTimeout(1500);
  await page.reload();
  await expect.poll(() => left(page)).toBe(before + 321);

  await context.setOffline(false);
  await expect(page.getByText(/Offline/)).toBeHidden();
  await page.waitForLoadState("networkidle");
  const saved = await page.evaluate(async () => {
    const d = new Date();
    const iso = [d.getFullYear(), d.getMonth() + 1, d.getDate()]
      .map((x) => String(x).padStart(2, "0"))
      .join("-");
    const day = await (await fetch(`/api/days/${iso}`)).json();
    return day.entries.filter((e: { kcal: number }) => e.kcal === 321).length;
  });
  expect(saved).toBe(1); // sent exactly once
});

test("a weigh-in is two taps from Today", async ({ page }) => {
  await page.getByRole("button", { name: /Log weight|Weighed in/ }).click();
  const sheet = page.getByRole("dialog");
  const field = sheet.getByLabel(/^Weight in/);
  await expect(field).toBeVisible();
  if (!(await field.inputValue())) await field.fill("80");
  const value = Number(await field.inputValue());
  await sheet.getByRole("button", { name: /more$/ }).click();
  await expect(field).toHaveValue((value + 0.1).toFixed(1));
  await sheet.getByRole("button", { name: "Save weight" }).click();
  await expect(sheet).toBeHidden();
});

test("food search results stay inside the sheet", async ({ page }) => {
  await page.getByRole("button", { name: "Log food" }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByRole("button", { name: "Search" }).click();
  await sheet.getByLabel("Search foods").fill("chicken");
  const results = sheet.getByRole("button", { name: /kcal$/ });
  await expect(results.first()).toBeVisible();
  const box = (await sheet.boundingBox())!;
  const viewport = page.viewportSize()!;
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(viewport.height + 1);
  // The field stays put while the list scrolls under it.
  const field = sheet.getByLabel("Search foods");
  const top = (await field.boundingBox())!.y;
  await results.last().scrollIntoViewIfNeeded();
  expect((await field.boundingBox())!.y).toBeCloseTo(top, 0);
});

test("every field in the food sheets is large enough that iOS won't zoom", async ({ page }) => {
  const sizes = () =>
    page
      .locator("input, select, textarea")
      .evaluateAll((all) => all.map((e) => parseFloat(getComputedStyle(e).fontSize)));
  const sheet = page.getByRole("dialog");
  await page.getByRole("button", { name: "Log food" }).click();
  for (const tab of ["Quick", "Search"]) {
    await sheet.getByRole("button", { name: tab }).click();
    await expect(sheet.getByLabel(tab === "Quick" ? "Calories" : "Search foods")).toBeVisible();
    expect(Math.min(...(await sizes()))).toBeGreaterThanOrEqual(16);
  }
  await sheet.getByLabel("Search foods").fill("avocado");
  await sheet
    .getByRole("button", { name: /^Avocados, raw/ })
    .first()
    .click();
  await expect(sheet.getByLabel("Unit")).toBeVisible();
  expect(Math.min(...(await sizes()))).toBeGreaterThanOrEqual(16);
});

test("an overshoot offers three ways back", async ({ page }) => {
  await page.getByRole("button", { name: "Log food" }).click();
  const sheet = page.getByRole("dialog");
  await sheet.getByRole("button", { name: "Quick" }).click();
  await sheet.getByLabel("Calories").fill("2600");
  await sheet.getByRole("button", { name: /^Log 2,600/ }).click();
  await sheet.getByRole("button", { name: "Done" }).click();
  await page.getByRole("button", { name: "See 3 options" }).first().click(); // today's, above yesterday's
  await expect(page.getByRole("radio")).toHaveCount(3);
  await page.getByRole("radio", { name: /Even spread/ }).click();
  await page.getByRole("button", { name: "Use even spread" }).click();
  await expect(page.getByText("Even spread is on", { exact: true }).first()).toBeVisible();
});

test("the solver hits a custom target", async ({ page }) => {
  await page.goto("/solver");
  await page.getByRole("button", { name: "Custom" }).click();
  for (const food of ["Chicken breast", "Rice", "Oil"]) {
    await page.getByRole("checkbox", { name: new RegExp(`^${food}`) }).click();
  }
  await page.getByRole("button", { name: "Solve with 3 foods" }).click();
  await expect(page.getByText("This hits your macros")).toBeVisible();
});

test("supplements: add, check off, and remove", async ({ page }) => {
  const name = `Magnesium ${Date.now() % 10_000}`;
  const card = page.getByRole("region", { name: "Supplements" });
  await card.getByRole("button", { name: "Add a supplement" }).click();
  await card.getByLabel("Supplement name and dose").fill(`${name}, 200 mg`);
  await card.getByRole("button", { name: "Add supplement" }).click();
  const box = card.getByRole("checkbox", { name: new RegExp(name) });
  await box.click();
  await expect(box).toHaveAttribute("aria-checked", "true");
  await page.waitForLoadState("networkidle");
  await page.reload();
  await expect(box).toHaveAttribute("aria-checked", "true"); // it reached the server

  await page.goto("/settings");
  await page.getByRole("link", { name: /^Supplements/ }).click();
  await page.getByRole("button", { name: `Remove ${name}` }).click();
  await expect(page.getByLabel(`Dose of ${name}`)).toBeHidden();
});

test("settings: net carbs and custom targets", async ({ page }) => {
  await page.goto("/settings");
  await page.getByRole("link", { name: /^Tracking/ }).click();
  const net = page.getByRole("switch", { name: /net carbs/i });
  await expect(net).toHaveAttribute("aria-checked", "false"); // off unless chosen
  await net.click();
  await expect(net).toHaveAttribute("aria-checked", "true");
  await page.goto("/");
  await expect(page.getByText("Net carbs").first()).toBeVisible();
  await page.goto("/settings?s=tracking");
  await page.getByRole("switch", { name: /net carbs/i }).click();
  await expect(page.getByRole("switch", { name: /net carbs/i })).toHaveAttribute("aria-checked", "false");

  await page.goto("/settings?s=targets");
  await page.getByRole("button", { name: "My own numbers" }).click();
  await page.getByLabel("Protein").fill("150");
  await page.getByLabel("Carbs").fill("200");
  await page.getByLabel("Fat").fill("60");
  await expect(page.getByText("1,940")).toBeVisible(); // 4 x 150 + 4 x 200 + 9 x 60
  // Not saved: the demo account's targets are left as they are.
  await page.getByRole("button", { name: "Calculated" }).click();
  await expect(page.getByLabel("Pace")).toBeVisible();
});

for (const path of ["/", "/log", "/trends", "/solver", "/settings"]) {
  test(`${path} fits a small phone with touch-sized controls`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    const found = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth - innerWidth,
      small: [...document.querySelectorAll("button, a, select, input, summary")]
        .filter((e) => e.checkVisibility())
        .map((e) => ({ name: e.getAttribute("aria-label") ?? e.textContent, box: e.getBoundingClientRect() }))
        .filter(({ box }) => box.width && (box.height < 43.5 || box.width < 40))
        .map(({ name, box }) => `${name} ${Math.round(box.width)}x${Math.round(box.height)}`),
      // iOS zooms the page in when a field's text is smaller than 16px
      zooms: [...document.querySelectorAll("input, select, textarea")]
        .filter((e) => parseFloat(getComputedStyle(e).fontSize) < 16)
        .map((e) => e.getAttribute("aria-label") ?? e.id),
    }));
    expect(found).toEqual({ overflow: 0, small: [], zooms: [] });
  });
}

test.describe("desktop", () => {
  test.use({ viewport: { width: 1440, height: 900 }, isMobile: false, hasTouch: false });

  test("the chat is docked to the right edge and yesterday's meals are one click away", async ({ page }) => {
    const chat = page.getByRole("complementary", { name: "Assistant" });
    const box = (await chat.boundingBox())!;
    expect(box.x + box.width).toBe(1440);
    expect(box.height).toBe(900);

    const before = await left(page);
    const again = chat.getByRole("listitem").filter({ hasText: "Breakfast" });
    const kcal = Number((await again.textContent())!.match(/([\d,]+) kcal/)![1].replace(",", ""));
    await again.getByRole("button", { name: "Log breakfast again" }).click();
    await expect.poll(async () => Math.abs((await left(page)) - before - kcal)).toBeLessThanOrEqual(2);
    await page.waitForLoadState("networkidle");
    await page.reload();
    await expect.poll(async () => Math.abs((await left(page)) - before - kcal)).toBeLessThanOrEqual(2);
  });
});
