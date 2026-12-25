import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import OnboardingChecklist from "./OnboardingChecklist";

const STEPS = [
  {
    key: "verify_email",
    label: "Verify your email",
    description: "Email confirmed.",
    complete: true,
    status: "complete",
    action_url: null,
    action_label: null,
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
    action_url: "/projects/new",
    action_label: "Start first scan",
  },
  {
    key: "review_findings",
    label: "Review findings",
    description: "Available once your first scan finishes.",
    complete: false,
    status: "todo",
    action_url: null,
    action_label: null,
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
  completion: { completed: 1, total: 4, percent: 25 },
};

function renderChecklist(props = {}) {
  return render(
    <MemoryRouter>
      <OnboardingChecklist status={ACTIVE_STATUS} {...props} />
    </MemoryRouter>
  );
}

describe("OnboardingChecklist", () => {
  it("renders progress, marks the next step, and links to its action", () => {
    renderChecklist();

    expect(screen.getByText("Go from zero to your first findings")).toBeInTheDocument();
    expect(screen.getByText("1 / 4 complete")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Setup progress" })).toHaveAttribute(
      "aria-valuenow",
      "25"
    );
    expect(screen.getByRole("progressbar", { name: "Setup progress" })).toHaveAttribute(
      "aria-valuetext",
      "1 of 4 steps complete"
    );
    expect(screen.getByText("Verify your email").closest("li")).toHaveTextContent("Completed");
    const nextStep = screen.getByText("Connect a repository").closest("li");
    expect(nextStep).toHaveAttribute("aria-current", "step");
    expect(nextStep).toHaveTextContent("Next step");
    expect(screen.getByRole("link", { name: "Create project" })).toHaveAttribute(
      "href",
      "/projects/new"
    );
    expect(screen.getByRole("link", { name: "Full guide" })).toHaveAttribute("href", "/onboarding");
    expect(screen.queryByText("Keep scanning automatically")).not.toBeInTheDocument();
  });

  it("shows running and attention states with truthful action labels", () => {
    const running = {
      ...ACTIVE_STATUS,
      should_show_welcome: false,
      next_step: "run_first_scan",
      steps: [
        { ...STEPS[0] },
        { ...STEPS[1], complete: true, status: "complete", action_url: "/project/p1" },
        {
          ...STEPS[2],
          status: "in_progress",
          action_url: "/project/p1",
          action_label: "Watch live scan",
        },
        STEPS[3],
      ],
      completion: { completed: 2, total: 4, percent: 50 },
    };
    const { rerender } = render(
      <MemoryRouter>
        <OnboardingChecklist status={running} />
      </MemoryRouter>
    );

    expect(screen.getByText("Finish setting up your workspace")).toBeInTheDocument();
    expect(screen.getByText("Running")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Watch live scan" })).toHaveAttribute(
      "href",
      "/project/p1"
    );

    rerender(
      <MemoryRouter>
        <OnboardingChecklist
          status={{
            ...running,
            steps: running.steps.map((step, index) =>
              index === 2
                ? {
                    ...step,
                    status: "attention",
                    action_url: "/project/p1",
                    action_label: "Open project to retry",
                  }
                : step
            ),
          }}
        />
      </MemoryRouter>
    );

    expect(screen.getByText("Needs attention")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open project to retry" })).toHaveAttribute(
      "href",
      "/project/p1"
    );
  });

  it("renders the full guide with optional automation and dismiss control", async () => {
    const user = userEvent.setup();
    const onDismiss = vi.fn();
    renderChecklist({ variant: "page", onDismiss });

    expect(screen.getByText("Keep scanning automatically")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review automation" })).toHaveAttribute(
      "href",
      "/projects/new"
    );
    expect(screen.queryByRole("link", { name: "Full guide" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Hide guide" }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });

  it("disables dismiss while the mutation is pending", () => {
    renderChecklist({ onDismiss: vi.fn(), isDismissing: true });
    expect(screen.getByRole("button", { name: "Hiding..." })).toBeDisabled();
  });
});
