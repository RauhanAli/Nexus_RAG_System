import { expect, type Page } from "@playwright/test";

export async function loginAs(page: Page, persona: "owner" | "member" | "viewer") {
  await page.goto("/login");
  await page.getByTestId(`demo-${persona}`).click();
  await page.waitForURL(/\/overview/);
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
}

/** Call the API with the page's session cookie and selected workspace. */
export async function apiCall(page: Page, path: string, init: { method?: string; data?: unknown } = {}) {
  const ws = await page.evaluate(() => localStorage.getItem("nexus.workspace"));
  const res = await page.request.fetch(`/api${path}`, { method: init.method ?? "GET", data: init.data, headers: ws ? { "X-Workspace-ID": ws } : {} });
  return { status: res.status(), body: res.status() === 204 ? null : await res.json().catch(() => null) };
}

export function navTo(page: Page, name: string) {
  return page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name, exact: true }).click();
}
