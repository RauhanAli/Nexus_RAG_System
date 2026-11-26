import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("mobile navigation uses a slide-out sheet", async ({ page }) => {
  await loginAs(page, "owner");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Search Playground" }).click();
  await expect(page.getByRole("heading", { name: "Search Playground" })).toBeVisible();
  // No horizontal overflow at phone width.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
