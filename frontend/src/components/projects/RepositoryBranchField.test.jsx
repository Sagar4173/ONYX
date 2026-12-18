import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

vi.mock("../../services/api", () => ({
  projectsAPI: { getRepositoryBranches: vi.fn() },
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

import { projectsAPI } from "../../services/api";
import RepositoryBranchField from "./RepositoryBranchField";

const REPO_URL = "https://github.com/lirantal/daloradius";

function Harness({
  initialBranch = "main",
  url = REPO_URL,
  accessToken = "",
  projectId,
}) {
  const [branch, setBranch] = useState(initialBranch);
  return (
    <RepositoryBranchField
      url={url}
      branch={branch}
      onBranchChange={setBranch}
      accessToken={accessToken}
      projectId={projectId}
      debounceMs={0}
    />
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("RepositoryBranchField", () => {
  it("auto-detects the default branch and renders a dropdown of remote branches", async () => {
    projectsAPI.getRepositoryBranches.mockResolvedValue({
      default_branch: "master",
      branches: ["master", "develop", "feature/x"],
    });

    render(<Harness initialBranch="main" />);

    const select = await screen.findByRole("combobox", { name: /branch/i });
    await waitFor(() => expect(select).toHaveValue("master"));
    expect(
      screen.getByRole("option", { name: "master (default)" })
    ).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "develop" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "feature/x" })).toBeInTheDocument();
    expect(projectsAPI.getRepositoryBranches).toHaveBeenCalledWith({
      repository_url: REPO_URL,
    });
  });

  it("lets the user select another branch", async () => {
    const user = userEvent.setup();
    projectsAPI.getRepositoryBranches.mockResolvedValue({
      default_branch: "master",
      branches: ["master", "develop"],
    });

    render(<Harness initialBranch="main" />);

    const select = await screen.findByRole("combobox", { name: /branch/i });
    await waitFor(() => expect(select).toHaveValue("master"));
    await user.selectOptions(select, "develop");

    expect(select).toHaveValue("develop");
  });

  it("keeps an existing configured branch when it exists remotely", async () => {
    projectsAPI.getRepositoryBranches.mockResolvedValue({
      default_branch: "master",
      branches: ["master", "develop"],
    });

    render(<Harness initialBranch="develop" />);

    const select = await screen.findByRole("combobox", { name: /branch/i });
    expect(select).toHaveValue("develop");
    expect(projectsAPI.getRepositoryBranches).toHaveBeenCalledTimes(1);
  });

  it("shows a manual input fallback and retries when branch loading fails", async () => {
    const user = userEvent.setup();
    projectsAPI.getRepositoryBranches
      .mockRejectedValueOnce({
        response: { data: { detail: "Repository not found or access denied." } },
      })
      .mockResolvedValueOnce({
        default_branch: "master",
        branches: ["master"],
      });

    render(<Harness initialBranch="main" />);

    await screen.findByText(/Repository not found or access denied/);
    expect(screen.getByRole("textbox", { name: /branch/i })).toHaveValue("main");

    await user.click(screen.getByRole("button", { name: /retry/i }));

    const select = await screen.findByRole("combobox", { name: /branch/i });
    await waitFor(() => expect(select).toHaveValue("master"));
    expect(projectsAPI.getRepositoryBranches).toHaveBeenCalledTimes(2);
  });

  it("passes access token and project id for private repositories", async () => {
    projectsAPI.getRepositoryBranches.mockResolvedValue({
      default_branch: "main",
      branches: ["main"],
    });

    render(
      <Harness
        initialBranch="main"
        accessToken="ghp_typedtoken"
        projectId="project-1"
      />
    );

    await waitFor(() =>
      expect(projectsAPI.getRepositoryBranches).toHaveBeenCalledWith({
        repository_url: REPO_URL,
        access_token: "ghp_typedtoken",
        project_id: "project-1",
      })
    );
  });

  it("does not fetch branches until a repository URL is entered", () => {
    render(<Harness initialBranch="main" url="" />);

    expect(projectsAPI.getRepositoryBranches).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox", { name: /branch/i })).toHaveValue("main");
  });
});
