import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { reportsAPI, labelsAPI } from "../../services/api";
import FindingCard from "./FindingCard";

vi.mock("../../services/api", () => ({
  labelsAPI: { setFindingLabel: vi.fn() },
  reportsAPI: { getFindingCode: vi.fn() },
}));

vi.mock("react-hot-toast", () => {
  const toastMock = Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() });
  return { default: toastMock };
});

const FINDING = {
  id: "f-1",
  severity: "high",
  scanner: "semgrep",
  title: "SQL Injection",
  description: "User input flows into query",
  file_path: "app.py",
  line_number: 12,
  remediation: "Use parameterized queries",
  triage_label: null,
};

function renderCard(props = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <FindingCard finding={FINDING} index={0} reportId="r1" scanId="s1" {...props} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  labelsAPI.setFindingLabel.mockResolvedValue({ triage_label: "accepted" });
  reportsAPI.getFindingCode.mockResolvedValue({
    available: true,
    source: "captured_context",
    file_path: "app.py",
    line_number: 12,
    start_line: 11,
    end_line: 13,
    lines: [
      { number: 11, text: "def query(user_id):" },
      { number: 12, text: 'cursor.execute(f"SELECT * FROM t WHERE id={user_id}")' },
    ],
  });
});

describe("FindingCard", () => {
  it("deep-links the title to the finding route", () => {
    renderCard();
    expect(screen.getByRole("link", { name: "SQL Injection" })).toHaveAttribute(
      "href",
      "/report/r1/finding/f-1"
    );
    expect(screen.getByText("app.py")).toBeInTheDocument();
  });

  it("labels compactly via the inline controls", async () => {
    const user = userEvent.setup();
    renderCard();
    await user.click(screen.getByRole("button", { name: "Label as Accept" }));
    expect(labelsAPI.setFindingLabel).toHaveBeenCalledWith("s1", "f-1", "accepted");
  });

  it("renders secret heuristic chips from the shared component", () => {
    renderCard({
      finding: {
        ...FINDING,
        scanner: "gitleaks",
        title: "Secret key leaked",
        metadata: { is_likely_real: false, is_placeholder: true },
      },
    });
    expect(screen.getByText("Placeholder Credential")).toBeInTheDocument();
  });

  it("marks the focused card and reports selection", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const { container } = renderCard({ focused: true, onSelect });
    expect(container.querySelector("[data-finding-card]")).toHaveClass("ring-1");
    await user.click(screen.getByRole("heading", { name: /SQL Injection/ }));
    expect(onSelect).toHaveBeenCalled();
  });

  it("opens the captured code context when the path is clicked", async () => {
    const user = userEvent.setup();
    renderCard();
    await user.click(screen.getByRole("button", { name: "View code for app.py:12" }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("app.py:12");
    expect(await screen.findByText(/SELECT \* FROM t/)).toBeInTheDocument();
    expect(reportsAPI.getFindingCode).toHaveBeenCalledWith("r1", "f-1");
  });

  it("links the path to the exact file and line on the source host", () => {
    const url = "https://github.com/acme/demo/blob/abc/app.py#L12";
    renderCard({ finding: { ...FINDING, source_url: url } });

    const link = screen.getByRole("link", { name: "Open app.py:12 in repository" });
    expect(link).toHaveAttribute("href", url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(
      screen.getByRole("button", { name: "View captured code for app.py:12" })
    ).toBeInTheDocument();
  });
});
