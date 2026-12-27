import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const useAuthMock = vi.fn();

vi.mock("../../services/api", () => ({
  projectsAPI: { getProjects: vi.fn() },
}));

vi.mock("../auth", () => ({
  useAuth: () => useAuthMock(),
}));

import { projectsAPI } from "../../services/api";
import { CommandPalette } from "./CommandPalette";

const LocationProbe = () => {
  const location = useLocation();
  return <span data-testid="location">{location.pathname}</span>;
};

function renderPalette(onClose = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const utils = render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <CommandPalette isOpen onClose={onClose} />
        <Routes>
          <Route path="*" element={<LocationProbe />} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>
  );
  return { ...utils, onClose };
}

beforeEach(() => {
  vi.clearAllMocks();
  useAuthMock.mockReturnValue({ user: { role: "admin" } });
  projectsAPI.getProjects.mockResolvedValue({ projects: [] });
});

describe("CommandPalette navigation actions", () => {
  it("offers navigation to the ML Dashboard", async () => {
    renderPalette();

    expect(await screen.findByText("Go to ML Dashboard")).toBeInTheDocument();
  });

  it("navigates to the ML Dashboard and closes on selection", async () => {
    const user = userEvent.setup();
    const { onClose } = renderPalette();

    await user.click(await screen.findByText("Go to ML Dashboard"));

    expect(screen.getByTestId("location")).toHaveTextContent("/admin/ml");
    expect(onClose).toHaveBeenCalled();
  });

  it("hides admin-only destinations from non-admin users", async () => {
    useAuthMock.mockReturnValue({ user: { role: "developer" } });
    renderPalette();

    expect(await screen.findByText("Go to Dashboard")).toBeInTheDocument();
    expect(screen.queryByText("Go to ML Dashboard")).not.toBeInTheDocument();
    expect(screen.queryByText("Go to User Management")).not.toBeInTheDocument();
    expect(screen.getByText("Go to Onboarding")).toBeInTheDocument();
  });

  it("loads projects through the real projects listing endpoint", async () => {
    projectsAPI.getProjects.mockResolvedValue({
      projects: [{ id: "proj-1", name: "Payments Service" }],
    });
    renderPalette();

    const project = await screen.findByText("Payments Service");
    expect(projectsAPI.getProjects).toHaveBeenCalledWith({ limit: 20 });
    expect(project).toBeInTheDocument();
  });
});
