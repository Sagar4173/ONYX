import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppContent } from "./App";

vi.mock("./components/auth", () => ({
  useAuth: () => ({ isAuthenticated: true, isLoading: false }),
  AuthProvider: ({ children }) => <>{children}</>,
  AuthRoutingHandler: () => <div>PUBLIC AUTH ROUTE</div>,
  AuthModal: () => null,
}));

vi.mock("./layouts", () => ({
  MainLayout: () => <div>MAIN LAYOUT</div>,
}));

vi.mock("./components/common", () => ({
  OnyxLockup: () => null,
}));

vi.mock("./components/common/ErrorBoundary", () => ({
  default: ({ children }) => <>{children}</>,
}));

const renderAt = (path) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <AppContent />
    </MemoryRouter>
  );

describe("AppContent authenticated routing", () => {
  it.each(["/verify-email?token=abc", "/verify-email/?token=abc", "/reset-password?token=abc"])(
    "renders the email link page instead of the app 404 for %s",
    (path) => {
      renderAt(path);
      expect(screen.getByText("PUBLIC AUTH ROUTE")).toBeInTheDocument();
      expect(screen.queryByText("MAIN LAYOUT")).not.toBeInTheDocument();
    }
  );

  it.each([
    "/landing",
    "/documentation",
    "/docs",
    "/legal",
    "/terms",
    "/privacy",
    "/about",
    "/contact",
    "/status",
  ])("renders the standalone public page while signed in for %s", (path) => {
    renderAt(path);
    expect(screen.getByText("PUBLIC AUTH ROUTE")).toBeInTheDocument();
    expect(screen.queryByText("MAIN LAYOUT")).not.toBeInTheDocument();
  });

  it("still renders the main layout for signed-in app routes", () => {
    renderAt("/dashboard");
    expect(screen.getByText("MAIN LAYOUT")).toBeInTheDocument();
  });
});
