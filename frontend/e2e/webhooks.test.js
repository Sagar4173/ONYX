import { createHmac } from "node:crypto";

import { test, expect, request as playwrightRequest } from "@playwright/test";

import {
  apiBaseURL,
  authHeaders,
  E2E_WEBHOOK_SECRET,
  loginSeededUser,
} from "./e2e-helpers";

test.describe("Signed webhook ingestion", () => {
  test.skip(
    !E2E_WEBHOOK_SECRET,
    "Set E2E_WEBHOOK_SECRET to match the backend WEBHOOK_SECRET to run webhook tests"
  );

  let apiContext;
  let session;

  test.beforeAll(async () => {
    apiContext = await playwrightRequest.newContext();
    session = await loginSeededUser(apiContext);
  });

  test.afterAll(async () => {
    await apiContext?.dispose();
  });

  function buildPayload() {
    const suffix = Date.now().toString(36);
    return {
      repository_url: "https://example.invalid/onyx-e2e.git",
      branch: "main",
      commit_hash: `e2e-webhook-${suffix}`,
      commit_message: "E2E webhook push",
      commit_author: "ONYX E2E",
      event_type: "push",
    };
  }

  async function postWebhook(headers, rawBody) {
    return apiContext.post(`${apiBaseURL}/webhook/`, {
      headers: { "content-type": "application/json", ...headers },
      data: rawBody,
    });
  }

  test("rejects unsigned and incorrectly signed payloads", async () => {
    const rawBody = JSON.stringify(buildPayload());

    const unsigned = await postWebhook({}, rawBody);
    expect(unsigned.status()).toBe(401);

    const wrongSignature = createHmac("sha256", "wrong-secret")
      .update(rawBody)
      .digest("hex");
    const badHmac = await postWebhook(
      { "x-hub-signature-256": `sha256=${wrongSignature}` },
      rawBody
    );
    expect(badHmac.status()).toBe(401);

    const badSecretHeader = await postWebhook(
      { "x-onyx-webhook-secret": "wrong-secret" },
      rawBody
    );
    expect(badSecretHeader.status()).toBe(401);
  });

  test("accepts a correct HMAC and exposes the event to authenticated users", async () => {
    const payload = buildPayload();
    const rawBody = JSON.stringify(payload);
    const signature = createHmac("sha256", E2E_WEBHOOK_SECRET)
      .update(rawBody)
      .digest("hex");

    const accepted = await postWebhook(
      { "x-hub-signature-256": `sha256=${signature}` },
      rawBody
    );
    expect(accepted.status(), await accepted.text()).toBe(200);

    const acceptedBody = await accepted.json();
    expect(acceptedBody.status).toBe("accepted");
    expect(acceptedBody.event_id).toBeTruthy();

    const unauthenticated = await apiContext.get(
      `${apiBaseURL}/webhook/events/${acceptedBody.event_id}`
    );
    expect(unauthenticated.status()).toBe(401);

    const eventResponse = await apiContext.get(
      `${apiBaseURL}/webhook/events/${acceptedBody.event_id}`,
      { headers: authHeaders(session) }
    );
    expect(eventResponse.status(), await eventResponse.text()).toBe(200);

    const event = await eventResponse.json();
    expect(event.event_id).toBe(acceptedBody.event_id);
    expect(event.repository_url).toBe(payload.repository_url);
    expect(event.branch).toBe(payload.branch);
    expect(event.commit_hash).toBe(payload.commit_hash);
  });

  test("accepts the shared secret header", async () => {
    const payload = buildPayload();
    const response = await postWebhook(
      { "x-onyx-webhook-secret": E2E_WEBHOOK_SECRET },
      JSON.stringify(payload)
    );

    expect(response.status(), await response.text()).toBe(200);
  });
});
