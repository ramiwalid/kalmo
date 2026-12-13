import { expect, test } from "@playwright/test";

test("a new person can sign up, log out and log back in", async ({ page }) => {
  const email = `e2e${Date.now()}@example.com`;
  await page.goto("/");
  await page.waitForURL("**/login"); // signed-out visitors land here
  await page.getByRole("link", { name: "Create an account" }).click();
  await page.waitForURL("**/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct horse");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByLabel("Sign-up code")).toBeFocused(); // it can't be left out
  await page.getByLabel("Sign-up code").fill(process.env.SIGNUP_CODE ?? "any code works in development");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL("**/setup");

  await page.evaluate(() => fetch("/api/auth/logout", { method: "POST" }));
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("wrong horse");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText("Email or password is incorrect")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill("correct horse");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Log in" }).click();
  await page.waitForURL("**/setup");
});

test("forgot password confirms without saying whether the account exists", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot your password?" }).click();
  await page.waitForURL("**/forgot-password"); // both pages have an Email field
  await page.getByLabel("Email").fill(`nobody${Date.now()}@example.com`);
  await page.getByRole("button", { name: "Send the link" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
});

test("a bad reset link offers a new one", async ({ page }) => {
  await page.goto("/reset-password");
  await expect(page.getByRole("heading", { name: "This link is incomplete" })).toBeVisible();
  await page.goto("/login");
  await page.goto("/reset-password#made-up");
  await page.getByLabel("New password").fill("brand new horse");
  await page.getByRole("button", { name: "Save and log in" }).click();
  await expect(page.getByText(/expired or was already used/)).toBeVisible();
  await page.getByRole("link", { name: "Send a new link" }).click();
  await page.waitForURL("**/forgot-password");
});

for (const path of ["/login", "/signup", "/forgot-password", "/reset-password#x"]) {
  test(`${path} fits a small phone without scrolling or zooming`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 640 });
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const found = await page.evaluate(() => ({
      wide: document.documentElement.scrollWidth - innerWidth,
      tall: document.documentElement.scrollHeight - innerHeight,
      small: [...document.querySelectorAll("button, a, input")]
        .filter((e) => e.checkVisibility() && e.getBoundingClientRect().height < 43.5)
        .map((e) => e.textContent),
      zooms: [...document.querySelectorAll("input")].filter(
        (e) => parseFloat(getComputedStyle(e).fontSize) < 16,
      ).length,
    }));
    expect(found).toEqual({ wide: 0, tall: 0, small: [], zooms: 0 });
  });
}
