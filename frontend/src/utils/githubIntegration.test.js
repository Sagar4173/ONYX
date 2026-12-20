import { describe, it, expect } from "vitest";
import {
  GITHUB_CALLBACK_MESSAGES,
  GITHUB_SCOPE_DISCLOSURE,
  getGitHubAccessLabel,
  getGitHubCallbackNotice,
  getGitHubConnectionState,
  stripGitHubCallbackParams,
} from "./githubIntegration";

describe("githubIntegration helpers", () => {
  it("discloses broad repo scope, read-only use, and fine-grained alternative", () => {
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("ONYX requests repo, read:user, and offline_access.");
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("repo scope is broad");
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("never to push or change them");
    expect(GITHUB_SCOPE_DISCLOSURE).toContain("fine-grained access token");
  });

  it("parses connected and allowlisted error callback codes", () => {
    expect(getGitHubCallbackNotice("github=connected")).toEqual({
      kind: "success",
      code: "connected",
      message: GITHUB_CALLBACK_MESSAGES.connected.message,
    });
    expect(getGitHubCallbackNotice("github=error&code=access_denied")).toEqual({
      kind: "error",
      code: "access_denied",
      message: GITHUB_CALLBACK_MESSAGES.access_denied.message,
    });
    expect(
      getGitHubCallbackNotice(new URLSearchParams("github=error&code=insufficient_scope")).code
    ).toBe("insufficient_scope");
  });

  it("maps unknown callback codes to exchange_failed and ignores absent markers", () => {
    expect(getGitHubCallbackNotice("github=error&code=evil<script>").code).toBe("exchange_failed");
    expect(getGitHubCallbackNotice("github=error")).toMatchObject({
      kind: "error",
      code: "exchange_failed",
    });
    expect(getGitHubCallbackNotice("tab=api")).toBeNull();
  });

  it("strips only callback markers and preserves other query params", () => {
    const cleaned = stripGitHubCallbackParams("tab=api&github=error&code=access_denied&keep=1");
    expect(cleaned.get("tab")).toBe("api");
    expect(cleaned.get("keep")).toBe("1");
    expect(cleaned.has("github")).toBe(false);
    expect(cleaned.has("code")).toBe(false);
  });

  it("derives connection states from status responses", () => {
    expect(getGitHubConnectionState(null)).toBe("loading");
    expect(getGitHubConnectionState({ configured: false, state: "disconnected" })).toBe(
      "unconfigured"
    );
    expect(getGitHubConnectionState({ configured: true, state: "disconnected" })).toBe(
      "disconnected"
    );
    expect(getGitHubConnectionState({ configured: true, state: "connected" })).toBe("connected");
    expect(getGitHubConnectionState({ configured: true, state: "needs_reauthorization" })).toBe(
      "needs_reauthorization"
    );
    expect(getGitHubConnectionState({ configured: true, state: "unexpected" })).toBe(
      "disconnected"
    );
  });

  it("labels inspection access methods without secrets", () => {
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "github_connection" })).toBe(
      "Connected via GitHub"
    );
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "saved_token" })).toBe(
      "Checked with saved project token"
    );
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "explicit_token" })).toBe(
      "Checked with access token"
    );
    expect(getGitHubAccessLabel({ provider: "github", credential_used: "none" })).toBe(
      "Publicly accessible"
    );
    expect(getGitHubAccessLabel(null)).toBe("");
  });
});
