import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../../services/api", () => ({
  authAPI: {
    getGoogleSSOConfig: vi.fn().mockResolvedValue({ enabled: false }),
  },
}));

const auth = vi.hoisted(() => ({
  login: vi.fn(),
  googleLogin: vi.fn(),
  completeGoogleLogin: vi.fn(),
  resendVerificationEmail: vi.fn(),
}));

vi.mock("./AuthContext", () => ({
  useAuth: () => auth,
}));

const { default: toast } = await import("react-hot-toast");
const { LoginForm } = await import("./LoginForm");

describe("LoginForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows a post-verification notice inline", () => {
    render(<LoginForm notice="Email verified. Sign in to open your workspace." />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Email verified. Sign in to open your workspace."
    );
  });

  it("offers to resend verification when sign-in is blocked for an unverified email", async () => {
    const user = userEvent.setup();
    auth.login.mockRejectedValueOnce({
      response: {
        status: 403,
        data: {
          detail:
            "Email verification required. Please verify your email to log in, or request a new verification link.",
        },
      },
    });
    auth.resendVerificationEmail.mockResolvedValueOnce({
      message: "Verification email sent successfully",
    });
    render(<LoginForm />);

    await user.type(
      screen.getByPlaceholderText("Enter your email or username"),
      "pending@example.com"
    );
    await user.type(screen.getByPlaceholderText("Enter your password"), "StrongPassword123!");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Verify your email to sign in");
    expect(alert).toHaveTextContent("pending@example.com");

    await user.click(screen.getByRole("button", { name: "Resend verification email" }));
    expect(auth.resendVerificationEmail).toHaveBeenCalledWith("pending@example.com");
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith("Verification email sent successfully")
    );
  });

  it("explains how to recover when the user signed in with a username", async () => {
    const user = userEvent.setup();
    auth.login.mockRejectedValueOnce({
      response: {
        status: 403,
        data: { detail: "Email verification required. Please verify your email to log in." },
      },
    });
    render(<LoginForm />);

    await user.type(screen.getByPlaceholderText("Enter your email or username"), "pendinguser");
    await user.type(screen.getByPlaceholderText("Enter your password"), "StrongPassword123!");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Use your email address instead of your username");
    expect(
      screen.queryByRole("button", { name: "Resend verification email" })
    ).not.toBeInTheDocument();
  });
});
