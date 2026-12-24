import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const getReports = vi.fn();

vi.mock("../services/api", () => ({
  reportsAPI: { getReports: (...args) => getReports(...args) },
}));

import Reports from "./Reports";

const REPORT_ROW = {
  id: "r1",
  project_name: "Payments Service",
  scan_id: "scan-1",
  repository_url: "https://github.com/acme/payments",
  branch: "main",
  status: "completed",
  created_at: "2026-10-17T00:00:00Z",
  total_findings: 4,
  findings_by_severity: { critical: 1, high: 1, medium: 1, low: 1, info: 0 },
  duration_seconds: 20,
  commit_hash: "abc",
  security_score: 60,
  scan_types: ["sast"],
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Reports />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Reports page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getReports.mockImplementation((params) =>
      Promise.resolve({
        reports: [REPORT_ROW],
        pagination: {
          total: 25,
          skip: (params.page - 1) * params.per_page,
          limit: params.per_page,
          has_more: params.page < 2,
          page: params.page,
          per_page: params.per_page,
          total_pages: 2,
        },
      })
    );
  });

  it("uses the backend pagination contract and loads the next page", async () => {
    const user = userEvent.setup();
    renderPage();

    expect(await screen.findByText("Payments Service")).toBeInTheDocument();
    expect(screen.getByText("25 reports")).toBeInTheDocument();
    expect(getReports).toHaveBeenCalledWith({
      search: "",
      status: "",
      sort_by: "created_at",
      sort_order: "desc",
      page: 1,
      per_page: 24,
    });

    await user.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() =>
      expect(getReports).toHaveBeenCalledWith(expect.objectContaining({ page: 2, per_page: 24 }))
    );
  });
});
