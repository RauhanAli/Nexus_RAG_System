import { expect, test } from "@playwright/test";
import { apiCall, loginAs, navTo } from "./helpers";

test("unauthenticated users are sent to sign in", async ({ page }) => {
  await page.goto("/documents");
  await page.waitForURL(/\/login\?next=%2Fdocuments/);
  await expect(page.getByRole("heading", { name: "Sign in to NEXUS" })).toBeVisible();
});

test("wrong password shows an error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Work email").fill("ava.chen@meridian.example");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Incorrect" })).toContainText("Incorrect email or password");
});

test("overview shows live KPIs and labels demo data", async ({ page }) => {
  await loginAs(page, "owner");
  await expect(page.getByText("fictional demonstration data")).toBeVisible();
  await expect(page.getByText("Documents indexed")).toBeVisible();
  await expect(page.getByText("Query volume")).toBeVisible();
});

test("search returns a grounded, cited answer with a pipeline trace", async ({ page }) => {
  test.setTimeout(120_000);
  await loginAs(page, "owner");
  await navTo(page, "Search Playground");
  await page.getByTestId("search-input").fill("What is the minimum password length?");
  await page.getByTestId("search-submit").click();
  await expect(page.getByTestId("answer-text")).toContainText("14 characters", { timeout: 90_000 }); // first query may load models
  await expect(page.getByText("verified").first()).toBeVisible();
  await page.getByRole("button", { name: "Citation 1" }).first().click();
  await expect(page.getByRole("heading", { name: "Pipeline trace" })).toBeVisible();
  const trace = page.getByRole("heading", { name: "Pipeline trace" }).locator("xpath=ancestor::section[1]");
  for (const stage of ["Dense search", "BM25 search", "Fusion", "Reranking"]) await expect(trace.getByText(stage, { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/search\?id=/);
});

test("restricted documents are invisible to members but not to owners", async ({ page, browser }) => {
  const q = "What is the salary band for an L5 Senior Software Engineer?";
  await loginAs(page, "member");
  const asMember = await apiCall(page, "/search", { method: "POST", data: { query: q } });
  expect(asMember.status).toBe(200);
  expect(JSON.stringify(asMember.body.results)).not.toContain("Compensation Bands");
  expect(asMember.body.answer.text).not.toContain("165");

  const owner = await browser.newPage();
  await loginAs(owner, "owner");
  const asOwner = await apiCall(owner, "/search", { method: "POST", data: { query: q } });
  expect(JSON.stringify(asOwner.body.results)).toContain("Compensation Bands");
  await owner.close();
});

test("viewers cannot upload or edit", async ({ page }) => {
  await loginAs(page, "viewer");
  await navTo(page, "Documents");
  await expect(page.getByRole("heading", { name: "Documents" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Upload" })).toHaveCount(0);
  const res = await apiCall(page, "/documents/upload", { method: "POST" });
  expect([403, 422]).toContain(res.status);
});

test("upload a document, watch it index, then delete it", async ({ page }) => {
  await loginAs(page, "owner");
  await page.goto("/documents?upload=1");
  const name = `e2e-note-${Date.now()}.md`;
  await page.getByTestId("upload-input").setInputFiles({
    name, mimeType: "text/markdown",
    buffer: Buffer.from(`# E2E Travel Note\n\nThe e2e-only quokka allowance is 42 credits per trip.\n\nRun ${name}.\n`),
  });
  await page.getByTestId("upload-submit").click();
  // Filter by filename: the title is only known once extraction has run.
  await page.getByPlaceholder("Filter by title or filename").fill(name.replace(".md", ""));
  await page.getByRole("row").filter({ hasText: name }).locator("a[href^='/documents/']").first().click();
  await page.waitForURL(/\/documents\/[0-9a-f-]{36}/);
  await expect(page.getByText("Indexed", { exact: true }).first()).toBeVisible({ timeout: 45_000 });
  await page.getByRole("tab", { name: /Chunks/ }).click();
  await expect(page.getByText("quokka allowance").first()).toBeVisible();
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete document" }).click();
  await page.waitForURL(/\/documents(\?.*)?$/);
});

test("changing chunking requires an explicit reindex", async ({ page }) => {
  await loginAs(page, "owner");
  await page.goto("/pipelines/new");
  const name = `E2E pipeline ${Date.now()}`;
  await page.getByPlaceholder("e.g. Hybrid + Rerank, 300-token chunks").fill(name);
  await expect(page.getByTestId("impact")).toContainText("Uses ready index");
  await page.getByLabel("Chunk size (tokens)").fill("333");
  await expect(page.getByTestId("impact")).toContainText(/A new index is required|exists but is pending/);
  await page.getByTestId("pipeline-save").click();
  await expect(page.getByRole("heading", { name: "This change requires reindexing" })).toBeVisible();
  await page.getByRole("button", { name: "Save without building" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(page.getByText("This index has not been built.")).toBeVisible();
  await expect(page.getByTestId("build-index")).toBeVisible();
  // Clean up: archive the pipeline.
  const id = page.url().split("/").pop()!.split("?")[0];
  expect((await apiCall(page, `/pipelines/${id}`, { method: "DELETE" })).status).toBe(204);
});

test("compare two evaluation runs side by side", async ({ page }) => {
  await loginAs(page, "owner");
  await navTo(page, "Evaluation");
  const boxes = page.getByRole("checkbox", { name: "Select run for comparison" });
  await boxes.nth(1).click();
  await boxes.nth(2).click();
  await page.getByTestId("compare-btn").click();
  await expect(page.getByRole("heading", { name: "Compare runs" })).toBeVisible();
  await expect(page.getByText("MRR@10").first()).toBeVisible();
  await expect(page.getByText("Per-case changes")).toBeVisible();
});

test("experiment shows arms, results and computed findings", async ({ page }) => {
  await loginAs(page, "owner");
  await navTo(page, "Experiments");
  await page.getByText("Does hybrid retrieval + reranking beat dense-only?").click();
  await expect(page.getByText("Computed findings")).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Arm D" })).toBeVisible();
});

test("trace waterfall opens from observability", async ({ page }) => {
  await loginAs(page, "owner");
  await navTo(page, "Observability");
  const row = page.getByRole("row").filter({ hasText: "search.request" }).first();
  await row.locator("a[href^='/observability/traces/']").click();
  await page.waitForURL(/\/observability\/traces\//);
  const waterfall = page.getByRole("heading", { name: "Waterfall" }).locator("xpath=ancestor::section[1]");
  await expect(waterfall.getByRole("button", { name: /retrieve\.rerank/ }).first()).toBeVisible();
});
