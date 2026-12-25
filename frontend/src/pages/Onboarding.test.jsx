import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../services/api", () => ({
  onboardingAPI: {
    getStatus: vi.fn(),
    dismiss: vi.fn(),
    restart: vi.fn(),
    completeStep: vi.fn(),
  },
  getApiErrorMessage: (_error, fallback) => fallback,
}));

const { onboardingAPI } = await import("../services/api");
const { default: Onboarding } = await import("./Onboarding");

const STEPS = [
  {
    key: "verify_email",
    label: "Verify your email",
    description: "Email confirmed.",
    complete: true,
    status: "complete",
  },
  {
    key: "create_project",
    label: "Connect a repository",
    description: "Create your first project.",
    complete: false,
    status: "todo",
    action_url: "/projects/new",
    action_label: "Create project",
  },
  {
    key: "run_first_scan",
    label: "Run your first scan",
    description: "Start a baseline scan.",
    complete: false,
    status: "todo",
  },
  {
    key: "review_findings",
    label: "Review findings",
    description: "Available once your first scan finishes.",
    complete: false,
    status: "todo",
  },
];

const ACTIVE_STATUS = {
  eligible: true,
  completed: false,
  dismissed: false,
  show_checklist: true,
  should_show_welcome: true,
  next_step: "create_project",
  steps: STEPS,
  optional_steps: [
    {
      key: "automation",
      label: "Keep scanning automatically",
      description: "Enable auto-scan on push or add a recurring schedule.",
      complete: false,
      status: "todo",
      action_url: "/projects/new",
      action_label: "Review automation",
    },
  ],
  counts: { projects: 0, scans: 0 },
  latest_report: null,
  latest_completed_report: null,
  completion: { completed: 1, total: 4, percent: 25 },
};

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Onboarding />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Onboarding page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the full checklist and transitions to paused after hiding", async () => {
    const user = userEvent.setup();
    onboardingAPI.getStatus.mockResolvedValue(ACTIVE_STATUS);
    onboardingAPI.dismiss.mockResolvedValue({
      ...ACTIVE_STATUS,
      show_checklist: false,
      dismissed: true,
      next_step: null,
    });
    onboardingAPI.restart.mockResolvedValue(ACTIVE_STATUS);
    renderPage();

    expect(await screen.findByRole("heading", { name: "Getting started" })).toBeInTheDocument();
    expect(screen.getByText("Keep scanning automatically")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Hide guide" }));
    expect(
      await screen.findByRole("heading", { name: "Pick up where you left off" })
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Resume setup" }));
    expect(
      await screen.findByRole("heading", { name: "Go from zero to your first findings" })
    ).toBeInTheDocument();
    expect(onboardingAPI.restart).toHaveBeenCalledTimes(1);
  });

  it("shows the completion summary with report and optional automation links", async () => {
    onboardingAPI.getStatus.mockResolvedValue({
      ...ACTIVE_STATUS,
      show_checklist: false,
      should_show_welcome: false,
      completed: true,
      next_step: null,
      completion: { completed: 4, total: 4, percent: 100 },
      counts: { projects: 1, scans: 1 },
      latest_report: { id: "r1", status: "completed", project_name: "Alpha" },
      latest_completed_report: { id: "r1", status: "completed", project_name: "Alpha" },
      optional_steps: [
        {
          ...ACTIVE_STATUS.optional_steps[0],
          complete: true,
          action_url: "/project/p1?tab=settings",
        },
      ],
    });
    renderPage();

    expect(
      await screen.findByRole("heading", { name: "Your workspace is set up" })
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open latest report" })).toHaveAttribute(
      "href",
      "/report/r1"
    );
    expect(screen.getByText("Keep scanning automatically")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review automation" })).toHaveAttribute(
      "href",
      "/project/p1?tab=settings"
    );
    expect(screen.queryByRole("button", { name: "Hide guide" })).not.toBeInTheDocument();
  });

  it("does not interrupt legacy accounts with a setup guide", async () => {
    onboardingAPI.getStatus.mockResolvedValue({
      ...ACTIVE_STATUS,
      eligible: false,
      completed: true,
      show_checklist: false,
      next_step: null,
    });
    renderPage();

    expect(await screen.findByText("You already have history here")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open dashboard" })).toHaveAttribute(
      "href",
      "/dashboard"
    );
  });
});
