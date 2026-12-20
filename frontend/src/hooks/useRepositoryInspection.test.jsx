import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, renderHook } from "@testing-library/react";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, projectsAPI: { inspectRepository: vi.fn() } };
});

const { projectsAPI } = await import("../services/api");
const { useRepositoryInspection, INVALID_CREDENTIAL_COPY } =
  await import("./useRepositoryInspection");

const READY = {
  status: "ready",
  provider: "github",
  visibility: "public",
  credential_used: "none",
  default_branch: "main",
  branches: ["main", "dev"],
  branches_truncated: false,
  repository: { name: "app", full_name: "acme/app", is_private: false },
  category_suggestion: null,
};

async function advance(ms) {
  await act(async () => {
    vi.advanceTimersByTime(ms);
    await Promise.resolve();
    await Promise.resolve();
  });
}

describe("useRepositoryInspection", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
  });
  afterEach(() => vi.useRealTimers());

  it("stays idle for an empty URL", async () => {
    const { result } = renderHook(() => useRepositoryInspection({ repositoryUrl: "   " }));
    expect(result.current.state.status).toBe("idle");
    await advance(1000);
    expect(projectsAPI.inspectRepository).not.toHaveBeenCalled();
  });

  it("debounces 400 ms and sends trimmed URL with project_id", async () => {
    projectsAPI.inspectRepository.mockResolvedValue(READY);
    const { result, rerender } = renderHook(
      ({ url }) => useRepositoryInspection({ repositoryUrl: url, projectId: "p1" }),
      { initialProps: { url: "  https://github.com/acme/app  " } }
    );
    expect(result.current.state.status).toBe("checking");
    await advance(399);
    expect(projectsAPI.inspectRepository).not.toHaveBeenCalled();
    await advance(1);
    expect(projectsAPI.inspectRepository).toHaveBeenCalledWith({
      repository_url: "https://github.com/acme/app",
      project_id: "p1",
    });
    expect(result.current.state.status).toBe("ready");
    expect(result.current.state.result.branches).toEqual(["main", "dev"]);
    rerender({ url: "https://github.com/acme/other" });
    expect(result.current.state.status).toBe("checking");
    expect(result.current.state.result).toBeNull();
  });

  it("maps credential_required without a token and clears credentials on URL change", async () => {
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "authentication_required",
      provider: "github",
    });
    const { result, rerender } = renderHook(
      ({ url }) => useRepositoryInspection({ repositoryUrl: url }),
      { initialProps: { url: "https://github.com/acme/private" } }
    );
    await advance(400);
    expect(result.current.state).toMatchObject({
      status: "credential_required",
      reason: "authentication_required",
      tokenError: null,
    });
    rerender({ url: "" });
    expect(result.current.state.status).toBe("idle");
  });

  it("checks an explicit token and shows exact invalid credential copy on rejection", async () => {
    projectsAPI.inspectRepository.mockResolvedValue({
      status: "credential_required",
      reason: "access_denied",
      provider: "github",
    });
    const { result } = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://github.com/acme/private" })
    );
    let response;
    await act(async () => {
      response = await result.current.checkWithToken("bad-token-value");
    });
    expect(projectsAPI.inspectRepository).toHaveBeenLastCalledWith({
      repository_url: "https://github.com/acme/private",
      access_token: "bad-token-value",
    });
    expect(response.status).toBe("credential_required");
    expect(result.current.state.tokenError).toBe(INVALID_CREDENTIAL_COPY);
    expect(JSON.stringify(result.current.state)).not.toContain("bad-token-value");
  }, 10000);

  it("maps unreachable reasons and retries the inspection", async () => {
    projectsAPI.inspectRepository.mockResolvedValueOnce({
      status: "unreachable",
      reason: "timeout",
    });
    const { result } = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://git.example.com/team/app" })
    );
    await advance(400);
    expect(result.current.state).toMatchObject({ status: "unreachable", reason: "timeout" });
    projectsAPI.inspectRepository.mockResolvedValueOnce(READY);
    await act(async () => {
      await result.current.retry();
    });
    expect(result.current.state.status).toBe("ready");
  });

  it("maps safe 400 token errors to credential_required and URL errors to unreachable", async () => {
    projectsAPI.inspectRepository.mockRejectedValueOnce({
      response: {
        status: 400,
        data: {
          detail:
            "Stored project token could not be decrypted. Update the project token and try again.",
        },
      },
    });
    const { result } = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://github.com/acme/private" })
    );
    await advance(400);
    expect(result.current.state.status).toBe("credential_required");
    expect(result.current.state.tokenError).toContain(
      "Stored project token could not be decrypted"
    );

    projectsAPI.inspectRepository.mockRejectedValueOnce({
      response: { status: 400, data: { detail: "Repository URL is not allowed" } },
    });
    const second = renderHook(() =>
      useRepositoryInspection({ repositoryUrl: "https://blocked.example/a/b" })
    );
    await advance(400);
    expect(second.result.current.state).toMatchObject({
      status: "unreachable",
      error: "Repository URL is not allowed",
    });
  });

  it("ignores stale responses after the URL changes", async () => {
    let resolveFirst;
    projectsAPI.inspectRepository.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveFirst = resolve;
        })
    );
    const { result, rerender } = renderHook(
      ({ url }) => useRepositoryInspection({ repositoryUrl: url }),
      { initialProps: { url: "https://github.com/acme/first" } }
    );
    await advance(400);
    rerender({ url: "https://github.com/acme/second" });
    await act(async () => {
      resolveFirst(READY);
      await Promise.resolve();
    });
    expect(result.current.state.status).toBe("checking");
    expect(result.current.state.result).toBeNull();
  });
});
