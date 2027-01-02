import { expect, test } from "@playwright/test";

for (const [pack, service] of [["salon", "Haircut"], ["gym", "Trial class"]]) {
  test(pack + " preview journey", async ({ page }) => {
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      return url.origin === "http://127.0.0.1:3000" ? route.continue() : route.abort();
    });
    await page.goto("/studio/preview-" + pack);
    await expect(page.getByText(/Synthetic preview/)).toBeVisible();
    await page.getByRole("article").filter({ has: page.getByRole("heading", { name: service }) })
      .getByRole("button", { name: "Choose" }).click();
    await page.getByLabel("Email for the reply").fill("not-an-email");
    await page.getByRole("button", { name: "Request service" }).click();
    expect(await page.getByLabel("Email for the reply").evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(false);
    await page.getByLabel("Email for the reply").fill("demo@example.com");
    await page.getByRole("button", { name: "Request service" }).click();
    await expect(page.getByText("Reference: DEMO-PREVIEW")).toBeVisible();
    await expect(page.getByText("Nothing was stored.")).toBeVisible();
    if (await page.evaluate(() => matchMedia("(prefers-reduced-motion: reduce)").matches)) {
      await expect(page.locator(".studio-shell button").first()).toHaveCSS("transition-duration", "0s");
    }
  });
}
