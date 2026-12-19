import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

// Core browser journey from section 13: create case, upload three sources, inspect the
// graph, submit a decision, refresh and export. Uses fictional fixtures only.
const FIXTURES = fileURLToPath(new URL("../../backend/tests/fixtures/demo", import.meta.url));

async function signIn(page: Page, name: RegExp) {
  await page.goto("/sign-in");
  await page.getByRole("button", { name }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
}

async function uploadSource(page: Page, kind: string, file: string) {
  await page.getByLabel("Source type").selectOption(kind);
  await page.getByLabel("File", { exact: true }).setInputFiles(path.join(FIXTURES, file));
  await page.getByRole("button", { name: "Upload and parse" }).click();
  await expect(
    page.getByRole("region", { name: "Add evidence" }).getByRole("status").filter({ hasText: `${file}:` }),
  ).toBeVisible();
}

test("analyst and reviewer complete the E1-E3 demonstration", async ({ browser }) => {
  const analyst = await (await browser.newContext()).newPage();
  await signIn(analyst, /Asha/);
  await analyst.getByRole("link", { name: "Cases", exact: true }).click();
  const title = `E2E demo ${Date.now()}`;
  await analyst.getByLabel("Title").fill(title);
  await analyst.getByRole("button", { name: "Create case" }).click();
  await expect(analyst.getByRole("heading", { name: title })).toBeVisible();
  const caseId = analyst.url().split("/cases/")[1]!.split("?")[0]!;

  await uploadSource(analyst, "email", "email.txt");
  await uploadSource(analyst, "sign_in", "sign_in.csv");
  await uploadSource(analyst, "network", "network.jsonl");
  await analyst.getByRole("button", { name: /Analyze 3 sources/ }).click();
  await expect(analyst.locator("header, main").getByText("Completed").first()).toBeVisible({ timeout: 30_000 });

  // Assign the reviewer through the API (membership UI is an admin feature).
  const res = await analyst.request.put(`/api/v1/cases/${caseId}/members`, {
    data: { user_id: "rev", permission: "reviewer" },
    headers: { "X-Requested-With": "sentinelmesh" },
  });
  expect(res.status()).toBe(204);

  // Graph tab: select the rejected link and see the evidence against it.
  await analyst.getByRole("tab", { name: "Graph" }).click();
  await analyst.getByRole("row", { name: /E1 ↔ E2/ }).click();
  await expect(analyst.getByText("Evidence against the link")).toBeVisible();
  await expect(
    analyst.getByRole("listitem").filter({ hasText: /account differs: account_a vs account_b/ }),
  ).toBeVisible();
  await expect(analyst.getByRole("row", { name: /E2 ↔ E3/ })).toContainText("Supported");

  // Reviewer records a decision, reloads, and the report preserves both views.
  const reviewer = await (await browser.newContext()).newPage();
  await signIn(reviewer, /Ravi/);
  await reviewer.goto(`/cases/${caseId}?tab=review`);
  await reviewer.getByRole("row", { name: /E1 ↔ E2/ }).click();
  await reviewer.getByLabel(/Agree with the system/).check();
  await reviewer.getByLabel("Reason").fill("Different accounts and no alias mapping.");
  await reviewer.getByRole("button", { name: "Save decision" }).click();
  await expect(reviewer.getByRole("row", { name: /E1 ↔ E2/ })).toContainText("Confirmed by reviewer");
  await reviewer.reload();
  await reviewer.getByRole("row", { name: /E1 ↔ E2/ }).click();
  await expect(reviewer.getByText("Different accounts and no alias mapping.")).toBeVisible();

  const runId = new URL(reviewer.url()).searchParams.get("run");
  const report = await reviewer.request.get(
    `/api/v1/cases/${caseId}/runs/${runId ?? (await latestRun(reviewer, caseId))}/report`,
  );
  const body = await report.json();
  const row = body.links.find((l: { left: string; right: string }) => l.left === "E1" && l.right === "E2");
  expect(row.status).toBe("rejected");
  expect(row.human_decision.decision).toBe("confirm");
});

async function latestRun(page: Page, caseId: string) {
  const runs = await (await page.request.get(`/api/v1/cases/${caseId}/runs`)).json();
  return runs[0].id as string;
}
