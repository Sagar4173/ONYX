import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import SecretHistoryPanel from "./SecretHistoryPanel";

vi.mock("../../services/api", () => ({
  projectsAPI: { getProjects: vi.fn() },
  secretHistoryAPI: {
    list: vi.fn(),
    summary: vi.fn(),
    trends: vi.fn(),
    getRecord: vi.fn(),
    updateResponse: vi.fn(),
  },
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

const { projectsAPI, secretHistoryAPI } = await import("../../services/api");

const record = {
  id: "record-1",
  secret_type: "AWS Access Key",
  file_path: "config.py",
  line_number: 3,
  severity: "high",
  status: "active",
  response_status: "needs_review",
  response_owner: null,
  appearance_count: 2,
  last_seen_at: "2026-12-15T09:00:00Z",
};

const guidance = {
  id: "aws",
  title: "AWS access key",
  summary: "Invalidate the key and review CloudTrail.",
  steps: [{ title: "Deactivate the key", body: "Do this first." }],
  provider_url: "https://docs.aws.amazon.com/iam",
  disclaimer: "ONYX cannot confirm whether this credential is active.",
};

function detail(canRespond) {
  return {
    record,
    response: {
      status: "needs_review",
      owner: null,
      events: [],
      revision: 0,
    },
    guidance,
    can_respond: canRespond,
  };
}

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SecretHistoryPanel />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  projectsAPI.getProjects.mockResolvedValue({
    projects: [
      { id: "p1", name: "Alpha" },
      { id: "p2", name: "Beta" },
    ],
  });
  secretHistoryAPI.list.mockResolvedValue({ total: 1, records: [record] });
  secretHistoryAPI.summary.mockResolvedValue({
    total: 1,
    active: 1,
    resolved: 0,
    dismissed: 0,
    responses: {
      needs_review: 1,
      confirmed: 0,
      rotated: 0,
      false_positive: 0,
      accepted_risk: 0,
    },
  });
  secretHistoryAPI.trends.mockResolvedValue({ trends: [] });
  secretHistoryAPI.getRecord.mockResolvedValue(detail(false));
});

describe("SecretHistoryPanel", () => {
  it("loads the first accessible project and its records", async () => {
    renderPanel();

    expect(await screen.findByText("AWS Access Key")).toBeInTheDocument();
    expect(screen.getByLabelText("Project")).toHaveValue("p1");
    expect(secretHistoryAPI.list).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ limit: 20, offset: 0 })
    );
    expect(screen.getByText("Needs review")).toBeInTheDocument();
  });

  it("switches response filters and active-only detection", async () => {
    renderPanel();
    await screen.findByText("AWS Access Key");

    await userEvent.click(screen.getByRole("button", { name: "Confirmed" }));
    await waitFor(() => {
      const lastCall = secretHistoryAPI.list.mock.calls.at(-1);
      expect(lastCall[1]).toMatchObject({ responseStatus: "confirmed" });
    });

    await userEvent.click(screen.getByLabelText("Active detections only"));
    await waitFor(() => {
      const lastCall = secretHistoryAPI.list.mock.calls.at(-1);
      expect(lastCall[1]).toMatchObject({ status: "active" });
    });
  });

  it("opens the read-only response modal for a team member", async () => {
    renderPanel();
    await screen.findByText("AWS Access Key");

    await userEvent.click(
      screen.getByRole("button", {
        name: "Review AWS Access Key in config.py",
      })
    );

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(secretHistoryAPI.getRecord).toHaveBeenCalledWith("record-1");
    expect(await screen.findByText(/only an admin, security manager/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Evidence note/)).not.toBeInTheDocument();
  });

  it("submits a response for a project owner", async () => {
    secretHistoryAPI.getRecord.mockResolvedValue(detail(true));
    renderPanel();
    await screen.findByText("AWS Access Key");

    await userEvent.click(
      screen.getByRole("button", {
        name: "Review AWS Access Key in config.py",
      })
    );
    await screen.findByRole("dialog");

    await userEvent.type(
      screen.getByLabelText(/Evidence note/),
      "Confirmed with the platform team"
    );
    await userEvent.click(screen.getByRole("button", { name: "Save response" }));

    await waitFor(() => {
      expect(secretHistoryAPI.updateResponse).toHaveBeenCalledWith("record-1", {
        status: "confirmed",
        note: "Confirmed with the platform team",
        reference: undefined,
        owner: undefined,
      });
    });
  });

  it("explains when no projects are available", async () => {
    projectsAPI.getProjects.mockResolvedValue({ projects: [] });
    renderPanel();

    expect(await screen.findByText("No projects available")).toBeInTheDocument();
    expect(secretHistoryAPI.list).not.toHaveBeenCalled();
  });
});
