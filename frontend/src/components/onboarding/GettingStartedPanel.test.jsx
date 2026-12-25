import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("react-hot-toast", () => {
  const toast = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toast, toast };
});

vi.mock("../../services/api", () => ({
  onboardingAPI: {
    getStatus: vi.fn(),
    dismiss: vi.fn(),
    restart: vi.fn(),
    completeStep: vi.fn(),
  },
  getApiErrorMessage: (_error, fallback) => fallback,
}));

const { onboardingAPI } = await import("../../services/api");
const { default: toast } = await import("react-hot-toast");
const { default: GettingStartedPanel } = await import("./GettingStartedPanel");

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
  optional_steps: [],
  completion: { completed: 1, total: 4, percent: 25 },
};

function renderPanel() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <GettingStartedPanel />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("GettingStartedPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("hides the guide and shows a resumable paused bar", async () => {
    const user = userEvent.setup();
    onboardingAPI.getStatus.mockResolvedValue(ACTIVE_STATUS);
    onboardingAPI.dismiss.mockResolvedValue({
      ...ACTIVE_STATUS,
      show_checklist: false,
      dismissed: true,
      next_step: null,
    });
    onboardingAPI.restart.mockResolvedValue(ACTIVE_STATUS);
    renderPanel();

    expect(await screen.findByText("Go from zero to your first findings")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Hide guide" }));
    await waitFor(() => expect(onboardingAPI.dismiss).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("region", { name: "Setup guide paused" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Resume setup" })).toBeInTheDocument();
    expect(toast).toHaveBeenCalledWith(
      "Setup guide hidden. Resume it anytime from this dashboard."
    );

    await user.click(screen.getByRole("button", { name: "Resume setup" }));
    await waitFor(() => expect(onboardingAPI.restart).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("Go from zero to your first findings")).toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledWith("Setup guide resumed.");
  });

  it("renders nothing for completed or legacy-ineligible workspaces", async () => {
    onboardingAPI.getStatus.mockResolvedValue({
      ...ACTIVE_STATUS,
      eligible: false,
      completed: true,
      show_checklist: false,
      next_step: null,
    });
    const { container, unmount } = renderPanel();
    await waitFor(() => expect(onboardingAPI.getStatus).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
    unmount();

    onboardingAPI.getStatus.mockResolvedValue({
      ...ACTIVE_STATUS,
      completed: true,
      show_checklist: false,
      next_step: null,
    });
    const second = renderPanel();
    await waitFor(() => expect(onboardingAPI.getStatus).toHaveBeenCalledTimes(2));
    expect(second.container).toBeEmptyDOMElement();
  });
});
