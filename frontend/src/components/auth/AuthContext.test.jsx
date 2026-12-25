import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { AuthProvider, useAuth } from "./AuthContext";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), {
    success: vi.fn(),
    error: vi.fn(),
  });
  return { default: toast, toast };
});

vi.mock("../../services/api.js", () => ({
  authAPI: {
    login: vi.fn(),
    register: vi.fn(),
    getProfile: vi.fn(),
    updateProfile: vi.fn(),
    resendVerificationEmail: vi.fn(),
    verifyEmail: vi.fn(),
    requestPasswordReset: vi.fn(),
    resetPassword: vi.fn(),
    googleLogin: vi.fn(),
    logout: vi.fn(),
  },
}));

const { default: toast } = await import("react-hot-toast");
const { authAPI } = await import("../../services/api.js");

const wrapper = ({ children }) => <AuthProvider>{children}</AuthProvider>;

describe("AuthContext", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("returns the created active user so registration can route to sign-in", async () => {
    const activeUser = {
      id: "user-1",
      email: "active@example.com",
      username: "active",
      full_name: "Active User",
      role: "viewer",
      status: "active",
      is_email_verified: true,
    };
    authAPI.register.mockResolvedValue(activeUser);

    const { result } = renderHook(() => useAuth(), { wrapper });
    let created;
    await act(async () => {
      created = await result.current.register({
        email: activeUser.email,
        username: activeUser.username,
        full_name: activeUser.full_name,
        password: "StrongPassword123!",
      });
    });

    expect(created).toEqual(activeUser);
    expect(created.status).toBe("active");
    expect(toast.success).toHaveBeenCalledWith("Account created. You can sign in now.");
  });

  it("keeps the pending user payload when verification is required", async () => {
    const pendingUser = {
      id: "user-2",
      email: "pending@example.com",
      username: "pending",
      full_name: "Pending User",
      role: "viewer",
      status: "pending_verification",
      is_email_verified: false,
    };
    authAPI.register.mockResolvedValue(pendingUser);

    const { result } = renderHook(() => useAuth(), { wrapper });
    let created;
    await act(async () => {
      created = await result.current.register({
        email: pendingUser.email,
        username: pendingUser.username,
        full_name: pendingUser.full_name,
        password: "StrongPassword123!",
      });
    });

    expect(created).toEqual(pendingUser);
    expect(toast.success).toHaveBeenCalledWith(
      "Registration successful! Check your inbox to verify your email before signing in."
    );
  });

  it("refreshes the profile when resend reports the email is already verified", async () => {
    const unverified = {
      id: "user-3",
      email: "legacy@example.com",
      username: "legacy",
      full_name: "Legacy User",
      role: "viewer",
      status: "active",
      is_email_verified: false,
    };
    localStorage.setItem("access_token", "access-token");
    localStorage.setItem("user_data", JSON.stringify(unverified));
    authAPI.getProfile.mockResolvedValue(unverified);

    const { result } = renderHook(() => useAuth(), { wrapper });
    await waitFor(() => expect(result.current.isAuthenticated).toBe(true));

    authAPI.resendVerificationEmail.mockResolvedValue({
      message: "Email is already verified",
    });
    authAPI.getProfile.mockResolvedValue({
      ...unverified,
      is_email_verified: true,
    });

    let response;
    await act(async () => {
      response = await result.current.resendVerificationEmail(unverified.email);
    });

    expect(response.message).toBe("Email is already verified");
    await waitFor(() => expect(result.current.user.is_email_verified).toBe(true));
    expect(toast.success).not.toHaveBeenCalledWith("Verification email sent! Check your inbox.");
  });
});
