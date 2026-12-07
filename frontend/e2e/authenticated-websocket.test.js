import { test, expect, request as playwrightRequest } from "@playwright/test";

import {
  authenticatePage,
  ensureSeededProject,
  loginSeededUser,
  startScan,
} from "./e2e-helpers";

test.describe("Authenticated WebSocket scan updates", () => {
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

  test("browser receives started and completed scan_update frames", async ({
    page,
  }) => {
    const frames = [];

    page.on("websocket", (socket) => {
      if (!socket.url().includes("/ws")) return;

      socket.on("framereceived", (event) => {
        try {
          frames.push(JSON.parse(event.payload));
        } catch {
          // Ignore non-JSON frames.
        }
      });
    });

    await authenticatePage(page, session);
    await page.goto(`/project/${project.id}`);

    await expect
      .poll(
        () =>
          frames.some(
            (frame) =>
              frame.type === "connection" &&
              frame.data?.authenticated === true
          ),
        { timeout: 20000 }
      )
      .toBe(true);

    const started = await startScan(apiContext, session, project);

    await expect
      .poll(
        () =>
          frames.some(
            (frame) =>
              frame.type === "scan_update" &&
              frame.data?.scan_id === started.scan_id &&
              frame.data?.status === "started"
          ),
        { timeout: 30000 }
      )
      .toBe(true);

    await expect
      .poll(
        () =>
          frames.some(
            (frame) =>
              frame.type === "scan_update" &&
              frame.data?.scan_id === started.scan_id &&
              frame.data?.status === "completed"
          ),
        { timeout: 60000 }
      )
      .toBe(true);

    const completedFrame = frames.find(
      (frame) =>
        frame.type === "scan_update" &&
        frame.data?.scan_id === started.scan_id &&
        frame.data?.status === "completed"
    );

    expect(completedFrame.data.total_findings).toBe(3);
    expect(completedFrame.data.findings_by_severity).toMatchObject({
      critical: 1,
      high: 1,
      low: 1,
    });
  });
});
