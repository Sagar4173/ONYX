import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import SecretResponseModal from "./SecretResponseModal";

vi.mock("../../services/api", () => ({
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

const record = {
  id: "record-1",
  secret_type: "AWS Access Key",
  file_path: "config.py",
  line_number: 3,
  status: "active",
  severity: "high",
  appearance_count: 2,
  last_seen_at: "2026-12-15T09:00:00Z",
};

const guidance = {
  id: "aws",
  title: "AWS access key",
  summary: "Invalidate the IAM access key, review CloudTrail, then replace it.",
  steps: [
    { title: "Deactivate the key", body: "Deactivate it in IAM first." },
    { title: "Review CloudTrail", body: "Check recent API calls." },
  ],
  provider_url: "https://docs.aws.amazon.com/iam",
  disclaimer: "ONYX cannot confirm whether this credential is still active.",
};

function detail(overrides = {}) {
  return {
    record,
    response: {
      status: "needs_review",
      owner: null,
      events: [],
      revision: 0,
    },
    guidance,
    can_respond: true,
    ...overrides,
  };
}

describe("SecretResponseModal", () => {
  it("renders guidance and lets a writer record a response", async () => {
    const onSubmit = vi.fn();
    render(
      <SecretResponseModal
        isOpen
        onClose={vi.fn()}
        detail={detail()}
        canRespond
        onSubmit={onSubmit}
      />
    );

    expect(screen.getByText(/Rotation guidance/)).toBeInTheDocument();
    expect(screen.getByText("Deactivate the key")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/Owner/), "Platform team");
    await userEvent.type(
      screen.getByLabelText(/Evidence note/),
      "Confirmed with the platform team"
    );
    expect(screen.getByLabelText(/Evidence note/)).toHaveValue("Confirmed with the platform team");
    await userEvent.type(
      screen.getByLabelText(/Evidence reference URL/),
      "https://example.com/audit/1"
    );
    await userEvent.click(screen.getByRole("button", { name: "Save response" }));

    expect(onSubmit).toHaveBeenCalledWith({
      status: "confirmed",
      note: "Confirmed with the platform team",
      reference: "https://example.com/audit/1",
      owner: "Platform team",
    });
  });

  it("hides the form for read-only team members", () => {
    render(
      <SecretResponseModal
        isOpen
        onClose={vi.fn()}
        detail={detail({ can_respond: false })}
        canRespond={false}
        onSubmit={vi.fn()}
      />
    );

    expect(screen.queryByLabelText(/Evidence note/)).not.toBeInTheDocument();
    expect(screen.getByText(/only an admin, security manager/i)).toBeInTheDocument();
  });

  it("requires a note when moving to a resolved state", async () => {
    const onSubmit = vi.fn();
    render(
      <SecretResponseModal
        isOpen
        onClose={vi.fn()}
        detail={detail({
          response: {
            status: "confirmed",
            owner: null,
            events: [],
            revision: 1,
          },
        })}
        canRespond
        onSubmit={onSubmit}
      />
    );

    await userEvent.click(screen.getByRole("button", { name: "Save response" }));

    expect(screen.getByText(/note of at least 5 characters/i)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("warns when a rotated credential is still detected", () => {
    render(
      <SecretResponseModal
        isOpen
        onClose={vi.fn()}
        detail={detail({
          record: { ...record, status: "active" },
          response: {
            status: "rotated",
            owner: "Platform team",
            events: [],
            revision: 2,
          },
        })}
        canRespond
        onSubmit={vi.fn()}
      />
    );

    expect(screen.getByText(/still detected in the repository/i)).toBeInTheDocument();
  });

  it("renders the timeline newest first and surfaces API errors", () => {
    render(
      <SecretResponseModal
        isOpen
        onClose={vi.fn()}
        detail={detail({
          response: {
            status: "rotated",
            owner: "Platform team",
            revision: 3,
            events: [
              {
                action: "confirmed",
                at: "2026-12-15T09:00:00Z",
                actor_type: "user",
                actor_name: "Test User",
                from_status: "needs_review",
                to_status: "confirmed",
                note: "Confirmed with platform",
              },
              {
                action: "rotated",
                at: "2026-12-15T10:00:00Z",
                actor_type: "user",
                actor_name: "Test User",
                from_status: "confirmed",
                to_status: "rotated",
                note: "Rotated in IAM",
                reference: "https://example.com/audit/1",
              },
            ],
          },
        })}
        canRespond
        error={{ response: { data: { detail: "Revision conflict" } } }}
        onSubmit={vi.fn()}
      />
    );

    const notes = screen.getAllByText(/Confirmed with platform|Rotated in IAM/);
    expect(notes[0]).toHaveTextContent("Rotated in IAM");
    expect(screen.getByText("Revision conflict")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Evidence reference/ })).toHaveAttribute(
      "href",
      "https://example.com/audit/1"
    );
  });
});
