import { useCallback, useEffect, useRef, useState } from "react";
import { getApiErrorMessage, projectsAPI } from "../services/api";

export const REPOSITORY_INSPECTION_DEBOUNCE_MS = 400;
export const INVALID_CREDENTIAL_COPY =
  "That credential could not access this repository. Check the token's repository access and try again.";

const IDLE_STATE = {
  status: "idle",
  result: null,
  error: null,
  tokenError: null,
  reason: null,
  provider: null,
  credentialWasExplicit: false,
};

const checkingState = (explicit = false) => ({
  ...IDLE_STATE,
  status: "checking",
  credentialWasExplicit: explicit,
});

export function useRepositoryInspection({
  repositoryUrl = "",
  projectId = null,
  debounceMs = REPOSITORY_INSPECTION_DEBOUNCE_MS,
  enabled = true,
} = {}) {
  const trimmedUrl = (repositoryUrl || "").trim();
  const [state, setState] = useState(IDLE_STATE);
  const requestIdRef = useRef(0);
  const urlRef = useRef(trimmedUrl);
  const projectIdRef = useRef(projectId);
  urlRef.current = trimmedUrl;
  projectIdRef.current = projectId;

  const inspect = useCallback(async ({ explicitToken = "" } = {}) => {
    const url = urlRef.current;
    if (!url) {
      requestIdRef.current += 1;
      setState(IDLE_STATE);
      return null;
    }
    const token = (explicitToken || "").trim();
    const requestId = ++requestIdRef.current;
    setState(checkingState(Boolean(token)));
    const payload = { repository_url: url };
    if (projectIdRef.current) payload.project_id = projectIdRef.current;
    if (token) payload.access_token = token;
    try {
      const data = await projectsAPI.inspectRepository(payload);
      if (requestId !== requestIdRef.current) return null;
      if (data?.status === "ready") {
        setState({ ...IDLE_STATE, status: "ready", result: data });
      } else if (data?.status === "credential_required") {
        setState({
          ...IDLE_STATE,
          status: "credential_required",
          reason: data.reason || "authentication_required",
          provider: data.provider || null,
          tokenError: token ? INVALID_CREDENTIAL_COPY : null,
          credentialWasExplicit: Boolean(token),
        });
      } else if (data?.status === "unreachable") {
        setState({
          ...IDLE_STATE,
          status: "unreachable",
          reason: data.reason || "provider_unavailable",
        });
      } else {
        setState({ ...IDLE_STATE, status: "unreachable", reason: "provider_unavailable" });
      }
      return data;
    } catch (error) {
      if (requestId !== requestIdRef.current) return null;
      const message = getApiErrorMessage(error, "Repository check failed. Try again.");
      const lower = message.toLowerCase();
      if (lower.includes("token") || lower.includes("credential")) {
        setState({
          ...IDLE_STATE,
          status: "credential_required",
          reason: "access_denied",
          tokenError: message,
          credentialWasExplicit: Boolean(token),
        });
      } else {
        setState({
          ...IDLE_STATE,
          status: "unreachable",
          reason: "invalid_url",
          error: message,
        });
      }
      return null;
    }
  }, []);

  useEffect(() => {
    requestIdRef.current += 1;
    const url = trimmedUrl;
    if (!enabled || !url) {
      setState(IDLE_STATE);
      return undefined;
    }
    setState(checkingState(false));
    const timer = setTimeout(() => {
      inspect();
    }, debounceMs);
    return () => clearTimeout(timer);
  }, [trimmedUrl, projectId, enabled, debounceMs, inspect]);

  return {
    state,
    retry: useCallback(() => inspect(), [inspect]),
    inspectNow: useCallback(() => inspect(), [inspect]),
    checkWithToken: useCallback((token) => inspect({ explicitToken: token }), [inspect]),
  };
}
