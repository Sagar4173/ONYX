import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthRoutingHandler } from "./AuthPages";
import { authAPI } from "../../services/api";

// These pages only touch the API client on mount/submit, so keep the module cheap.
vi.mock("../../services/api", () => ({
  api: { post: vi.fn(), get: vi.fn(), interceptors: { request: { use: vi.fn() } } },
  authAPI: {
    verifyEmail: vi.fn(),
    resendVerificationEmail: vi.fn(),
    getGoogleSSOConfig: vi.fn().mockResolvedValue({ enabled: false }),
  },
  getApiErrorMessage: (_error, fallback) => fallback,
}));

// No real auth session in these tests; only the public page shell is exercised.
vi.mock("./AuthContext", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    useAuth: () => ({
      isAuthenticated: false,
      user: null,
      resendVerificationEmail: vi.fn(),
      resetPassword: vi.fn(),
    }),
  };
});

const renderAt = (path) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <AuthRoutingHandler authModalOpen={false} setAuthModalOpen={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>
  );
};

const bodyText = () => document.body.textContent.replace(/\s+/g, " ");

/**
 * Every public marketing route must render its own page. The lazy imports are
 * declared once at module scope: when they were created during render, each
 * navigation produced a new lazy component that suspended again, so React kept
 * the previous page committed and the URL changed without the view following.
 *
 * Assertions read textContent because animated headings are split across
 * multiple elements and have no single accessible name.
 */
describe("AuthRoutingHandler public routes", () => {
  beforeEach(() => {
    // /status calls the public health endpoint on mount.
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              status: "healthy",
              commit: "0123456789abcdef0123456789abcdef01234567",
            }),
        })
      )
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it.each([
    ["/", /nothing ships unseen/i],
    ["/contact", /talk to the team/i],
    ["/documentation", /ONYX Documentation/i],
    ["/about", /shows its work/i],
    ["/privacy", /Privacy Policy/i],
    ["/terms", /Terms of Service/i],
    ["/legal", /Data Protection Policy/i],
    ["/status", /System status/i],
  ])("renders %s", async (path, copy) => {
    renderAt(path);

    // Landing content animates in, and the full suite runs in parallel, so give
    // the lazy chunk room to resolve.
    await waitFor(() => expect(bodyText()).toMatch(copy), { timeout: 5000 });
  });

  it("renders the verification failure page for an invalid token instead of a 404", async () => {
    authAPI.verifyEmail.mockRejectedValueOnce({
      response: { data: { detail: "Invalid or expired verification link" } },
    });
    renderAt("/verify-email?token=expired-token");

    await waitFor(() => expect(bodyText()).toMatch(/Verification failed/i), {
      timeout: 5000,
    });
    expect(bodyText()).toMatch(/That link didn't work/i);
    expect(bodyText()).toMatch(/Invalid or expired verification link/i);
  });

  it("renders the verification error when the token is missing", async () => {
    renderAt("/verify-email");

    await waitFor(() => expect(bodyText()).toMatch(/Verification failed/i), {
      timeout: 5000,
    });
    expect(bodyText()).toMatch(/missing its token/i);
  });

  it("works with a trailing slash on the verification route", async () => {
    authAPI.verifyEmail.mockResolvedValueOnce({ message: "Email verified" });
    renderAt("/verify-email/?token=valid-token");

    await waitFor(() => expect(bodyText()).toMatch(/Email confirmed/i), {
      timeout: 5000,
    });
  });

  it("waits for the user and carries the verified notice to sign in", async () => {
    const user = userEvent.setup();
    authAPI.verifyEmail.mockResolvedValueOnce({ message: "Email verified" });
    renderAt("/verify-email?token=valid-token");

    expect(await screen.findByText(/Email confirmed/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Continue to sign in" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Email verified. Sign in to open your workspace."
    );
    expect(bodyText()).toMatch(/Return to your workspace/i);
  });

  it("renders the password reset form for a token and an error without one", async () => {
    const { unmount } = renderAt("/reset-password?token=reset-token");
    await waitFor(() => expect(bodyText()).toMatch(/Choose a new password/i), {
      timeout: 5000,
    });
    unmount();

    renderAt("/reset-password/");
    await waitFor(() => expect(bodyText()).toMatch(/Invalid reset link/i), {
      timeout: 5000,
    });
  });
});
