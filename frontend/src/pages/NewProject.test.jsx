import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("../components/projects/ProjectSetupForm", () => ({
  default: ({ mode }) => <div data-testid="project-setup-form">Setup form mode {mode}</div>,
}));

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    githubIntegrationAPI: {
      getStatus: vi.fn(),
      connect: vi.fn(),
      getRepositories: vi.fn(),
      disconnect: vi.fn(),
    },
  };
});

const { default: NewProject } = await import("./NewProject");

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location-search">{location.search}</div>;
}

function renderNewProject(initialEntry = "/projects/new") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/projects/new"
            element={
              <>
                <NewProject />
                <LocationProbe />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return { ...view, queryClient, invalidateSpy };
}

describe("NewProject page", () => {
  beforeEach(() => vi.clearAllMocks());

  it("renders the page header, breadcrumb and shared create form without a callback notice", () => {
    renderNewProject();

    expect(screen.getByRole("heading", { level: 1, name: "New Project" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "Connect a repository, choose how ONYX scans it, and start tracking its security."
      )
    ).toBeInTheDocument();
    const breadcrumb = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(breadcrumb).toHaveTextContent("Projects");
    expect(breadcrumb).toHaveTextContent("New Project");
    expect(screen.getByTestId("project-setup-form")).toHaveTextContent("Setup form mode create");
    expect(screen.getByTestId("location-search")).toHaveTextContent("");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("announces a successful GitHub callback and removes OAuth markers from the URL", async () => {
    const { invalidateSpy } = renderNewProject(
      "/projects/new?github=connected&code=connected&source=card"
    );

    expect(await screen.findByRole("status")).toHaveTextContent("GitHub connected.");
    await waitFor(() =>
      expect(screen.getByTestId("location-search")).toHaveTextContent("?source=card")
    );
    expect(screen.queryByText(/github=connected/)).toBeNull();
    expect(screen.getByTestId("location-search").textContent).not.toContain("code=");
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["githubIntegrationStatus"] });
  });

  it("shows a safe error notice for a denied callback and clears the query markers", async () => {
    renderNewProject("/projects/new?github=error&code=access_denied");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("GitHub authorization was cancelled or denied.");
    await waitFor(() => expect(screen.getByTestId("location-search")).toHaveTextContent(""));
    expect(screen.getByTestId("project-setup-form")).toBeInTheDocument();
  });

  it("maps an unknown callback error code to the safe exchange failure message", async () => {
    renderNewProject("/projects/new?github=error&code=unexpected_value");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "GitHub connection could not be completed. Try connecting again."
    );
    expect(document.body.textContent).not.toContain("unexpected_value");
  });
});
