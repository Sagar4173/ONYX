import { expect } from "@playwright/test";

export const apiURL = process.env.E2E_API_URL || "http://localhost:8000";
export const apiBaseURL = `${apiURL}/api`;

export const E2E_EMAIL = process.env.E2E_EMAIL || "e2e@onyx-e2e.dev";
export const E2E_USERNAME = process.env.E2E_USERNAME || "e2e_user";
export const E2E_PASSWORD = process.env.E2E_PASSWORD || "E2ePassword123!";
export const E2E_PROJECT_NAME = process.env.E2E_PROJECT_NAME || "E2E Demo App";
export const E2E_REPO_URL =
  process.env.E2E_REPO_URL || "https://github.com/onyx-e2e/demo-app.git";
export const E2E_WEBHOOK_SECRET = process.env.E2E_WEBHOOK_SECRET || "";

export function authHeaders(session) {
  return { Authorization: `Bearer ${session.access_token}` };
}

export async function loginSeededUser(request) {
  const credentials = {
    username_or_email: E2E_EMAIL,
    password: E2E_PASSWORD,
  };

  let response = await request.post(`${apiBaseURL}/auth/login`, {
    data: credentials,
  });

  if (!response.ok()) {
    // Local runs may not have seeded the database. Fall back to registration
    // so the suite still works against an empty (non-CI) database.
    const registration = await request.post(`${apiBaseURL}/auth/register`, {
      data: {
        email: E2E_EMAIL,
        username: E2E_USERNAME,
        full_name: "E2E Test User",
        password: E2E_PASSWORD,
      },
    });
    if (![201, 400, 409].includes(registration.status())) {
      expect(
        registration.status(),
        `E2E account registration failed: ${await registration.text()}`
      ).toBe(201);
    }

    response = await request.post(`${apiBaseURL}/auth/login`, {
      data: credentials,
    });
  }

  expect(
    response.status(),
    `E2E login failed: ${await response.text()}`
  ).toBe(200);

  const session = await response.json();
  expect(session.access_token, "login response must include an access token").toBeTruthy();
  return session;
}

export async function ensureSeededProject(request, session) {
  const headers = authHeaders(session);
  const response = await request.get(`${apiBaseURL}/projects`, {
    headers,
    params: { search: E2E_PROJECT_NAME, limit: 100 },
  });
  expect(response.status(), await response.text()).toBe(200);

  const body = await response.json();
  const existing = (body.projects || []).find(
    (project) => project.name === E2E_PROJECT_NAME
  );
  if (existing) return existing;

  const created = await request.post(`${apiBaseURL}/projects/`, {
    headers,
    data: {
      name: E2E_PROJECT_NAME,
      description: "Deterministic project for authenticated E2E coverage.",
      category: "web_application",
      priority: "high",
      repository: { url: E2E_REPO_URL, branch: "main" },
      scan_config: {
        enabled_scanners: ["sast", "secrets", "sca"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 10,
        fail_on_critical: false,
      },
      tags: ["e2e", "seeded"],
    },
  });
  expect(created.status(), await created.text()).toBe(201);

  const project = await created.json();
  return {
    id: project.id,
    name: project.name,
    repository_url: project.repository?.url || E2E_REPO_URL,
    branch: project.repository?.branch || "main",
  };
}

export async function authenticatePage(page, session) {
  await page.addInitScript(
    (storedSession) => {
      localStorage.setItem("access_token", storedSession.access_token);
      localStorage.setItem("refresh_token", storedSession.refresh_token);
      localStorage.setItem("user_data", JSON.stringify(storedSession.user));
    },
    session
  );
}

export async function startScan(request, session, project) {
  const response = await request.post(`${apiBaseURL}/webhook/scan`, {
    headers: authHeaders(session),
    data: {
      repository_url: project.repository_url || E2E_REPO_URL,
      branch: project.branch || "main",
      scan_types: ["sast", "secrets", "sca"],
      project_id: project.id,
    },
  });
  expect(response.status(), await response.text()).toBe(202);
  return response.json();
}

export async function getScanStatus(request, session, scanId) {
  const response = await request.get(`${apiBaseURL}/webhook/scan/${scanId}/status`, {
    headers: authHeaders(session),
  });
  expect(response.status(), await response.text()).toBe(200);
  return response.json();
}

export async function waitForCompletedScan(
  request,
  session,
  scanId,
  { timeout = 60000, interval = 1000 } = {}
) {
  const deadline = Date.now() + timeout;
  let latest;

  while (Date.now() < deadline) {
    latest = await getScanStatus(request, session, scanId);
    if (["completed", "failed"].includes(latest.status)) {
      return latest;
    }
    await new Promise((resolve) => setTimeout(resolve, interval));
  }

  throw new Error(
    `scan ${scanId} did not finish within ${timeout}ms; last status: ${latest?.status}`
  );
}
