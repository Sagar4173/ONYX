import { test, expect, request as playwrightRequest } from "@playwright/test";

import {
  authenticatePage,
  authHeaders,
  ensureSeededProject,
  loginSeededUser,
  startScan,
  waitForCompletedScan,
  apiBaseURL,
} from "./e2e-helpers";

test.describe("Authenticated scan lifecycle", () => {
  let apiContext;
  let session;
  let project;

  test.beforeAll(async () => {
    apiContext = await playwrightRequest.newContext();
    session = await loginSeededUser(apiContext);
    project = await ensureSeededProject(apiContext, session);
  });

  test.afterAll(async () => {
    await apiContext?.dispose();
  });

  test("seeded account can open its seeded project", async ({ page }) => {
    await authenticatePage(page, session);
    await page.goto(`/project/${project.id}`);

    await expect(
      page.getByRole("heading", { name: project.name, level: 1 })
    ).toBeVisible({ timeout: 15000 });
  });

  test("manual scan completes with deterministic mock findings", async () => {
    const started = await startScan(apiContext, session, project);
    expect(started.status).toBe("pending");

    const completed = await waitForCompletedScan(
      apiContext,
      session,
      started.scan_id
    );

    expect(completed.status).toBe("completed");
    expect(completed.total_findings).toBe(3);
    expect(completed.findings_by_severity).toMatchObject({
      critical: 1,
      high: 1,
      medium: 0,
      low: 1,
    });
  });

  test("completed scan is visible through the authenticated reports API", async () => {
    const started = await startScan(apiContext, session, project);
    await waitForCompletedScan(apiContext, session, started.scan_id);

    const response = await apiContext.get(`${apiBaseURL}/reports`, {
      headers: authHeaders(session),
      params: { project_id: project.id, limit: 100 },
    });
    expect(response.status(), await response.text()).toBe(200);

    const body = await response.json();
    const report = (body.reports || []).find(
      (item) => item.scan_id === started.scan_id
    );

    expect(report, "completed scan must appear in reports").toBeTruthy();
    expect(report.status).toBe("completed");
    expect(report.total_findings).toBe(3);
  });

  test("scan status is protected by authentication", async ({ request }) => {
    const response = await request.get(
      `${apiBaseURL}/webhook/scan/does-not-exist/status`
    );
    expect(response.status()).toBe(401);
  });
});
