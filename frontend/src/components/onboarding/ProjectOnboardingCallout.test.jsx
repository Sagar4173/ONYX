import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import ProjectOnboardingCallout from "./ProjectOnboardingCallout";

const BASE_STATUS = {
  eligible: true,
  show_checklist: true,
  next_step: "run_first_scan",
  primary_project: { id: "p1" },
  latest_report: null,
  steps: [
    { key: "verify_email", complete: true, status: "complete" },
    { key: "create_project", complete: true, status: "complete" },
    {
      key: "run_first_scan",
      complete: false,
      status: "todo",
      action_url: "/project/p1",
      action_label: "Start first scan",
    },
    { key: "review_findings", complete: false, status: "todo" },
  ],
};

function renderCallout(status = BASE_STATUS, props = {}) {
  return render(
    <MemoryRouter>
      <ProjectOnboardingCallout status={status} projectId="p1" {...props} />
    </MemoryRouter>
  );
}

describe("ProjectOnboardingCallout", () => {
  it("invites the user to start the first scan", async () => {
    const user = userEvent.setup();
    const onStartScan = vi.fn();
    renderCallout(BASE_STATUS, { onStartScan });

    expect(screen.getByText("Getting started · Step 3 of 4")).toBeInTheDocument();
    expect(screen.getByText("Run your first scan")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Start first scan" }));
    expect(onStartScan).toHaveBeenCalledTimes(1);
  });

  it("reflects running and failed scans without offering duplicate start actions", () => {
    const running = {
      ...BASE_STATUS,
      steps: BASE_STATUS.steps.map((step, index) =>
        index === 2 ? { ...step, status: "in_progress" } : step
      ),
    };
    const { rerender } = renderCallout(running);
    expect(screen.getByText("Your first scan is running")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Start first scan/ })).not.toBeInTheDocument();

    rerender(
      <MemoryRouter>
        <ProjectOnboardingCallout
          status={{
            ...BASE_STATUS,
            steps: BASE_STATUS.steps.map((step, index) =>
              index === 2 ? { ...step, status: "attention" } : step
            ),
          }}
          projectId="p1"
          onStartScan={vi.fn()}
        />
      </MemoryRouter>
    );
    expect(screen.getByText("Your first scan did not finish")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start another scan" })).toBeInTheDocument();
  });

  it("links to the report when the first scan is ready to review", () => {
    renderCallout({
      ...BASE_STATUS,
      next_step: "review_findings",
      latest_report: { id: "r1", project_id: "p1", status: "completed" },
      steps: BASE_STATUS.steps.map((step, index) =>
        index === 2
          ? { ...step, complete: true, status: "complete" }
          : index === 3
            ? {
                ...step,
                action_url: "/report/r1",
                action_label: "Review findings",
              }
            : step
      ),
    });

    expect(screen.getByText("Your first scan is ready")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review findings" })).toHaveAttribute(
      "href",
      "/report/r1"
    );
  });

  it("stays hidden for other projects, completed guides, or earlier steps", () => {
    const { container, rerender } = renderCallout(BASE_STATUS, { projectId: "p2" });
    expect(container).toBeEmptyDOMElement();

    rerender(
      <MemoryRouter>
        <ProjectOnboardingCallout
          status={{ ...BASE_STATUS, show_checklist: false }}
          projectId="p1"
        />
      </MemoryRouter>
    );
    expect(container).toBeEmptyDOMElement();

    rerender(
      <MemoryRouter>
        <ProjectOnboardingCallout
          status={{ ...BASE_STATUS, next_step: "verify_email" }}
          projectId="p1"
        />
      </MemoryRouter>
    );
    expect(container).toBeEmptyDOMElement();
  });
});
