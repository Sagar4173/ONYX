import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

const { default: toast } = await import("react-hot-toast");
const { RegistrationSuccess } = await import("./RegistrationSuccess");

describe("RegistrationSuccess", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("previews the full onboarding journey and keeps sign-in and reset paths", async () => {
    const user = userEvent.setup();
    const onSwitchToLogin = vi.fn();
    const onSwitchToRegister = vi.fn();
    const onResendVerification = vi.fn().mockResolvedValue({ message: "sent" });
    render(
      <RegistrationSuccess
        email="new@example.com"
        onSwitchToLogin={onSwitchToLogin}
        onSwitchToRegister={onSwitchToRegister}
        onResendVerification={onResendVerification}
      />
    );

    expect(screen.getByText(/Step 1 of 4/)).toBeInTheDocument();
    expect(screen.getByText("new@example.com")).toBeInTheDocument();
    expect(screen.getByText("Connect a repository")).toBeInTheDocument();
    expect(screen.getByText("Run your first scan")).toBeInTheDocument();
    expect(screen.getByText("Review findings")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Resend verification email" }));
    expect(onResendVerification).toHaveBeenCalledWith("new@example.com");
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
    expect(await screen.findByText("Email resent")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Resend available in 60s/ })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Already verified? Sign in" }));
    expect(onSwitchToLogin).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Start over" }));
    expect(onSwitchToRegister).toHaveBeenCalledTimes(1);
  });

  it("surfaces resend delivery errors without claiming success", async () => {
    const user = userEvent.setup();
    const onResendVerification = vi.fn().mockRejectedValue({
      response: {
        data: {
          detail:
            "Verification email could not be sent. Check the server's email configuration or try again later.",
        },
      },
    });
    render(
      <RegistrationSuccess
        email="new@example.com"
        onSwitchToLogin={vi.fn()}
        onResendVerification={onResendVerification}
      />
    );

    await user.click(screen.getByRole("button", { name: "Resend verification email" }));

    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith(
        "Verification email could not be sent. Check the server's email configuration or try again later."
      )
    );
    expect(screen.queryByText("Email resent")).not.toBeInTheDocument();
  });
});
