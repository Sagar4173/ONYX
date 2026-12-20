export const GITHUB_SCOPE_DISCLOSURE =
  "ONYX requests repo, read:user, and offline_access. GitHub's repo scope is broad. " +
  "ONYX only uses this connection to inspect and read repositories, never to push or change them. " +
  "Use a fine-grained access token instead if you want narrower repository access.";

export const GITHUB_CALLBACK_MESSAGES = {
  connected: { kind: "success", message: "GitHub connected." },
  access_denied: { kind: "error", message: "GitHub authorization was cancelled or denied." },
  state_invalid: {
    kind: "error",
    message: "GitHub connection expired or could not be verified. Try connecting again.",
  },
  exchange_failed: {
    kind: "error",
    message: "GitHub connection could not be completed. Try connecting again.",
  },
  insufficient_scope: {
    kind: "error",
    message:
      "GitHub did not grant the required repository access. Reconnect and approve the requested scopes.",
  },
  unavailable: {
    kind: "error",
    message: "GitHub is temporarily unavailable. Try connecting again.",
  },
};

const ALLOWED_ERROR_CODES = new Set([
  "access_denied",
  "state_invalid",
  "exchange_failed",
  "insufficient_scope",
  "unavailable",
]);

export function getGitHubCallbackNotice(search) {
  const params = search instanceof URLSearchParams ? search : new URLSearchParams(search || "");
  if (!params.has("github")) return null;
  const marker = params.get("github");
  if (marker === "connected") {
    return {
      kind: "success",
      code: "connected",
      message: GITHUB_CALLBACK_MESSAGES.connected.message,
    };
  }
  const rawCode = params.get("code") || "";
  const code = ALLOWED_ERROR_CODES.has(rawCode) ? rawCode : "exchange_failed";
  const entry = GITHUB_CALLBACK_MESSAGES[code];
  return { kind: entry.kind, code, message: entry.message };
}

export function stripGitHubCallbackParams(search) {
  const params = new URLSearchParams(
    search instanceof URLSearchParams ? search.toString() : search || ""
  );
  params.delete("github");
  params.delete("code");
  return params;
}

export function getGitHubConnectionState(status) {
  if (!status) return "loading";
  if (!status.configured) return "unconfigured";
  if (status.state === "connected" || status.state === "needs_reauthorization") {
    return status.state;
  }
  return "disconnected";
}

export function getGitHubAccessLabel(inspection) {
  if (!inspection) return "";
  if (inspection.credential_used === "github_connection") return "Connected via GitHub";
  if (inspection.credential_used === "saved_token") return "Checked with saved project token";
  if (inspection.credential_used === "explicit_token") return "Checked with access token";
  if (inspection.provider === "github") return "Publicly accessible";
  return "Publicly accessible";
}
