import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

// Connect a folder in the UI, drop the demo files into it, and watch them be imported and
// analyzed without any manual upload. Needs E2E_WATCH_ROOT to point at the server's WATCH_ROOT.
const FIXTURES = fileURLToPath(new URL("../../backend/tests/fixtures/demo", import.meta.url));
const WATCH_ROOT = process.env.E2E_WATCH_ROOT;

test("files dropped into a connected folder are imported and analyzed", async ({ page }) => {
  test.skip(!WATCH_ROOT, "Set E2E_WATCH_ROOT to the server's WATCH_ROOT");
  await page.goto("/sign-in");
  await page.getByRole("button", { name: /Asha/ }).click();
  await page.getByRole("link", { name: "Cases", exact: true }).click();
  await page.getByLabel("Title").fill(`Connected folder ${Date.now()}`);
  await page.getByRole("button", { name: "Create case" }).click();
  await expect(page.getByRole("heading", { name: "Connected sources" })).toBeVisible();

  const folder = `e2e-${Date.now()}`;
  await page.getByRole("button", { name: "Connect a folder" }).click();
  await page.getByLabel("Folder name").fill(folder);
  await page.getByRole("button", { name: "Connect folder" }).click();
  const location = page.locator("code").filter({ hasText: folder });
  await expect(location).toBeVisible();

  const base = path.join(WATCH_ROOT!, folder);
  for (const [sub, file] of [["email", "email.txt"], ["sign_in", "sign_in.csv"], ["network", "network.jsonl"]]) {
    fs.mkdirSync(path.join(base, sub), { recursive: true });
    fs.copyFileSync(path.join(FIXTURES, file), path.join(base, sub, file));
  }
  await page.getByRole("button", { name: "Check now" }).click();

  await expect(page.getByText(/3 imported · 0 rejected/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("email.txt: 1 of 1 records accepted.")).toBeVisible();
  await expect(page.locator("main").getByText("Completed").first()).toBeVisible({ timeout: 30_000 });
  await page.getByRole("tab", { name: "Graph" }).click();
  await expect(page.getByRole("row", { name: /E2 ↔ E3/ })).toContainText("Supported");
  await expect(page.getByRole("row", { name: /E1 ↔ E2/ })).toContainText("Rejected");
});
