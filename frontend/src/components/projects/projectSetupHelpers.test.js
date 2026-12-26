import { describe, it, expect } from "vitest";
import {
  MISSING_REQUIREMENTS,
  EMPTY_REPOSITORY_MESSAGE,
  URL_CHANGE_CREDENTIAL_WARNING,
  createSetupState,
  setupFormReducer,
  applyInspectionResult,
  getSetupMissingRequirements,
  buildProjectPayload,
  humanizeRepositoryName,
  repositoryUrlFromGitHubItem,
  isCanonicalGitHubUrl,
  getEditCategorySuggestion,
  getSummaryAccessLabel,
  getSummaryRepositoryName,
  getSummaryCategoryLabel,
  isValidDastTargetUrl,
} from "./projectSetupHelpers";

const READY_PUBLIC = {
  status: "ready",
  result: {
    status: "ready",
    provider: "github",
    visibility: "public",
    credential_used: "none",
    default_branch: "main",
    branches: ["release", "main", "dev"].sort(),
    branches_truncated: false,
    repository: {
      name: "billing-api",
      full_name: "acme/billing-api",
      description: "Billing API",
      language: "Python",
      topics: ["api"],
      is_private: false,
    },
    category_suggestion: {
      category: "api_service",
      custom_category: null,
      label: "API Service",
      reason: "Suggested from repository name suffix -api",
    },
  },
};

const READY_PRIVATE_CONNECTION = {
  status: "ready",
  result: {
    ...READY_PUBLIC.result,
    visibility: "private",
    credential_used: "github_connection",
    repository: { ...READY_PUBLIC.result.repository, is_private: true },
  },
};

const PROJECT = {
  id: "p1",
  name: "Saved Project",
  description: "Saved description",
  category: "web_application",
  custom_category: null,
  priority: "high",
  status: "active",
  tags: ["prod"],
  repository: {
    url: "https://github.com/acme/web",
    branch: "main",
    credential_source: "token",
    has_saved_token: true,
    scan_paths: ["/src"],
    exclude_paths: ["/docs"],
  },
  scan_config: {
    enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
    auto_scan_on_push: true,
    scan_timeout_minutes: 45,
    scan_schedule: "0 2 * * *",
  },
};

function reduce(state, ...actions) {
  return actions.reduce((current, action) => setupFormReducer(current, action), state);
}

describe("projectSetupHelpers state", () => {
  it("builds a blank create state with all repository scanners enabled and no default category", () => {
    const state = createSetupState();
    expect(state.category).toBe("");
    expect(state.repository).toEqual({ url: "", branch: "", access_token: "" });
    expect(state.scan_config.enabled_scanners).toEqual([
      "bandit",
      "ai-app",
      "detect-secrets",
      "safety",
    ]);
    expect(state.name_pristine).toBe(true);
    expect(state.description_pristine).toBe(true);
    expect(state.category_touched).toBe(false);
    expect(state.has_saved_token).toBe(false);
  });

  it("hydrates edit state from saved project without touching saved hidden fields", () => {
    const state = createSetupState(PROJECT);
    expect(state.name).toBe("Saved Project");
    expect(state.repository.url).toBe("https://github.com/acme/web");
    expect(state.repository.branch).toBe("main");
    expect(state.repository.access_token).toBe("");
    expect(state.has_saved_token).toBe(true);
    expect(state.credential_source).toBe("token");
    expect(state.name_pristine).toBe(false);
    expect(state.category_touched).toBe(true);
    expect(state.scan_config.auto_scan_on_push).toBe(true);
    expect(state.scan_config.scan_timeout_minutes).toBe(45);
    expect(state.scan_config.dast_target_url).toBe("");
    expect(state.scan_config.host_audit_enabled).toBe(false);
  });

  it("validates DAST target URL syntax without credentials or control characters", () => {
    expect(isValidDastTargetUrl("https://staging.example.com/app?x=1")).toBe(true);
    expect(isValidDastTargetUrl("http://192.0.2.10:8080")).toBe(true);
    expect(isValidDastTargetUrl("")).toBe(false);
    expect(isValidDastTargetUrl("ftp://example.com")).toBe(false);
    expect(isValidDastTargetUrl("https://user:secret@example.com")).toBe(false);
    expect(isValidDastTargetUrl("https://example.com/a b")).toBe(false);
    expect(isValidDastTargetUrl("https://example.com/\u0001")).toBe(false);
  });

  it("requires DAST authorization, target URL and Lynis host-audit opt-in and resets opt-in on removal", () => {
    const base = {
      ...createSetupState(),
      name: "Billing",
      category: "web_application",
      repository: {
        url: "https://github.com/acme/billing-api",
        branch: "main",
        access_token: "",
      },
    };
    let state = reduce(base, { type: "SET_SCAN_MODE", mode: "full_assessment" });
    const options = { mode: "create", inspectionState: READY_PUBLIC };
    expect(getSetupMissingRequirements(state, options)).toContain(MISSING_REQUIREMENTS.DAST_TARGET);
    expect(getSetupMissingRequirements(state, options)).toContain(
      MISSING_REQUIREMENTS.DAST_AUTHORIZATION
    );

    state = reduce(state, {
      type: "SET_SCAN_FIELD",
      field: "dast_target_url",
      value: "https://user:secret@staging.example.com",
    });
    expect(getSetupMissingRequirements(state, options)).toContain(MISSING_REQUIREMENTS.DAST_TARGET);

    state = reduce(state, {
      type: "SET_SCAN_FIELD",
      field: "dast_target_url",
      value: "https://staging.example.com/app",
    });
    expect(getSetupMissingRequirements(state, options)).not.toContain(
      MISSING_REQUIREMENTS.DAST_TARGET
    );
    expect(getSetupMissingRequirements(state, options)).toContain(
      MISSING_REQUIREMENTS.DAST_AUTHORIZATION
    );
    state = reduce(state, {
      type: "SET_SCAN_FIELD",
      field: "dast_authorized",
      value: true,
    });
    expect(getSetupMissingRequirements(state, options)).not.toContain(
      MISSING_REQUIREMENTS.DAST_AUTHORIZATION
    );

    state = reduce(state, { type: "TOGGLE_SCANNER", scanner: "lynis" });
    expect(getSetupMissingRequirements(state, options)).toContain(MISSING_REQUIREMENTS.HOST_AUDIT);
    state = reduce(state, {
      type: "SET_SCAN_FIELD",
      field: "host_audit_enabled",
      value: true,
    });
    expect(getSetupMissingRequirements(state, options)).not.toContain(
      MISSING_REQUIREMENTS.HOST_AUDIT
    );

    const payload = buildProjectPayload(state, options);
    expect(payload.scan_config).toMatchObject({
      scan_mode: "full_assessment",
      enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety", "nuclei", "zap", "lynis"],
      dast_target_url: "https://staging.example.com/app",
      dast_authorized: true,
      host_audit_enabled: true,
    });

    state = reduce(state, { type: "TOGGLE_SCANNER", scanner: "lynis" });
    expect(state.scan_config.host_audit_enabled).toBe(false);

    // Changing the target clears the authorization attestation.
    state = reduce(state, {
      type: "SET_SCAN_FIELD",
      field: "dast_target_url",
      value: "https://other.example.com",
    });
    expect(state.scan_config.dast_authorized).toBe(false);
  });

  it("supports live application scans without a repository", () => {
    let state = reduce(
      createSetupState(),
      { type: "SET_FIELD", field: "name", value: "Live App" },
      { type: "SET_CATEGORY", category: "web_application" },
      { type: "SET_SCAN_MODE", mode: "live" }
    );
    expect(state.scan_config.enabled_scanners).toEqual(["nuclei", "zap"]);
    const options = { mode: "create" };
    let missing = getSetupMissingRequirements(state, options);
    expect(missing).not.toContain(MISSING_REQUIREMENTS.REPO_URL);
    expect(missing).not.toContain(MISSING_REQUIREMENTS.REPO_CHECK);
    expect(missing).toContain(MISSING_REQUIREMENTS.DAST_TARGET);
    expect(missing).toContain(MISSING_REQUIREMENTS.DAST_AUTHORIZATION);

    state = reduce(
      state,
      {
        type: "SET_SCAN_FIELD",
        field: "dast_target_url",
        value: "https://app.example.com",
      },
      { type: "SET_SCAN_FIELD", field: "dast_authorized", value: true }
    );
    missing = getSetupMissingRequirements(state, options);
    expect(missing).toEqual([]);
    const payload = buildProjectPayload(state, options);
    expect(payload).not.toHaveProperty("repository");
    expect(payload.scan_config).toEqual({
      scan_mode: "live",
      enabled_scanners: ["nuclei", "zap"],
      auto_scan_on_push: false,
      scan_timeout_minutes: 60,
      dast_target_url: "https://app.example.com",
      dast_authorized: true,
      host_audit_enabled: false,
    });
  });

  it("keeps repository scans static-only", () => {
    const state = createSetupState();
    expect(state.scan_config.scan_mode).toBe("repository");
    const options = { mode: "create", inspectionState: READY_PUBLIC };
    const missing = getSetupMissingRequirements(
      {
        ...state,
        name: "Billing",
        category: "web_application",
        repository: {
          ...state.repository,
          url: "https://github.com/acme/billing-api",
          branch: "main",
        },
      },
      options
    );
    expect(missing).toEqual([]);
  });

  it("hydrates a custom category as an active custom input", () => {
    const state = createSetupState({
      ...PROJECT,
      category: "other",
      custom_category: "Internal Tools",
    });
    expect(state.custom_category_active).toBe(true);
    expect(state.custom_category).toBe("Internal Tools");
  });

  it("clears URL-derived values but preserves user-touched metadata on URL change", () => {
    const state = reduce(
      createSetupState(),
      { type: "SET_FIELD", field: "name", value: "My Name" },
      { type: "SET_BRANCH", value: "main" },
      { type: "SET_TOKEN", value: "temp-token" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "Custom Kind" },
      { type: "TOKEN_VERIFIED" },
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/new" }
    );
    expect(state.name).toBe("My Name");
    expect(state.repository.branch).toBe("");
    expect(state.repository.access_token).toBe("");
    expect(state.token_verified).toBe(false);
    expect(state.category).toBe("other");
    expect(state.custom_category_active).toBe(true);
    expect(state.custom_category).toBe("Custom Kind");
  });

  it("clears pristine autofill, untouched suggestion, branch and token on URL change", () => {
    let state = reduce(createSetupState(), ...[]);
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.name).toBe("Billing Api");
    expect(state.category).toBe("api_service");
    expect(state.repository.branch).toBe("main");
    state = reduce(
      state,
      { type: "SET_TOKEN", value: "temp" },
      { type: "SET_REPOSITORY_URL", value: "" }
    );
    expect(state.name).toBe("");
    expect(state.description).toBe("");
    expect(state.category).toBe("");
    expect(state.suggestion_reason).toBe("");
    expect(state.repository.branch).toBe("");
    expect(state.repository.access_token).toBe("");
  });

  it("keeps touched name and category when URL changes", () => {
    let state = applyInspectionResult(createSetupState(), READY_PUBLIC, { mode: "create" });
    state = reduce(
      state,
      { type: "SET_FIELD", field: "name", value: "Custom" },
      { type: "SET_FIELD", field: "description", value: "Mine" },
      { type: "SET_CATEGORY", category: "library", custom_category: "" },
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/other" }
    );
    expect(state.name).toBe("Custom");
    expect(state.description).toBe("Mine");
    expect(state.category).toBe("library");
  });
});

describe("projectSetupHelpers inspection application and category rules", () => {
  it("selects default branch, autofills only pristine fields, and applies untouched suggestion in create mode", () => {
    const state = setupFormReducer(createSetupState(), {
      type: "APPLY_INSPECTION",
      inspection: READY_PUBLIC,
      mode: "create",
    });
    expect(state.repository.branch).toBe("main");
    expect(state.name).toBe("Billing Api");
    expect(state.description).toBe("Billing API");
    expect(state.category).toBe("api_service");
    expect(state.suggestion_reason).toBe("Suggested from repository name suffix -api");
  });

  it("does not overwrite touched metadata or category and never applies suggestions in edit mode", () => {
    let state = reduce(
      createSetupState(),
      { type: "SET_FIELD", field: "name", value: "Picked" },
      { type: "SET_FIELD", field: "description", value: "Chosen" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "Custom Kind" }
    );
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.name).toBe("Picked");
    expect(state.description).toBe("Chosen");
    expect(state.category).toBe("other");
    expect(state.custom_category_active).toBe(true);
    expect(state.custom_category).toBe("Custom Kind");

    const editState = applyInspectionResult(createSetupState(PROJECT), READY_PUBLIC, {
      mode: "edit",
    });
    expect(editState.category).toBe("web_application");
    expect(editState.name).toBe("Saved Project");
    expect(editState.repository.branch).toBe("main");
  });

  it("preserves an existing valid branch selection and falls back to default otherwise", () => {
    let state = reduce(createSetupState(), { type: "SET_BRANCH", value: "release" });
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.repository.branch).toBe("release");
    state = reduce(state, { type: "SET_BRANCH", value: "gone" });
    state = applyInspectionResult(state, READY_PUBLIC, { mode: "create" });
    expect(state.repository.branch).toBe("main");
  });

  it("handles an empty repository without inventing a branch", () => {
    const empty = {
      status: "ready",
      result: { ...READY_PUBLIC.result, default_branch: null, branches: [] },
    };
    const state = applyInspectionResult(createSetupState(), empty, { mode: "create" });
    expect(state.repository.branch).toBe("");
  });

  it("returns edit-only suggestions only when they differ from the saved category", () => {
    const state = createSetupState(PROJECT);
    expect(getEditCategorySuggestion(state, READY_PUBLIC.result.category_suggestion)).toEqual(
      READY_PUBLIC.result.category_suggestion
    );
    const matching = { ...PROJECT, category: "api_service" };
    expect(
      getEditCategorySuggestion(createSetupState(matching), READY_PUBLIC.result.category_suggestion)
    ).toBeNull();
    expect(getEditCategorySuggestion(state, null)).toBeNull();
  });

  it("humanizes repository names and converts canonical GitHub items to URLs", () => {
    expect(humanizeRepositoryName("billing-api")).toBe("Billing Api");
    expect(humanizeRepositoryName("acme/my-tool_v2.git")).toBe("My Tool V2");
    expect(humanizeRepositoryName("myAwesomeRepo")).toBe("My Awesome Repo");
    expect(humanizeRepositoryName("")).toBe("");
    expect(repositoryUrlFromGitHubItem({ html_url: "https://github.com/acme/app" })).toBe(
      "https://github.com/acme/app"
    );
    expect(repositoryUrlFromGitHubItem({ full_name: "acme/app" })).toBe(
      "https://github.com/acme/app"
    );
    expect(repositoryUrlFromGitHubItem({})).toBe("");
  });

  it("accepts only strict canonical https://github.com/owner/repo URLs", () => {
    expect(isCanonicalGitHubUrl("https://github.com/acme/app")).toBe(true);
    expect(isCanonicalGitHubUrl("https://github.com/acme/app.git")).toBe(true);
    for (const value of [
      "http://github.com/acme/app",
      "https://www.github.com/acme/app",
      "https://github.com/acme/app/extra",
      "https://github.com/acme",
      "https://user:pass@github.com/acme/app",
      "https://github.com:443/acme/app",
      "https://github.com/acme/app?x=1",
      "https://github.com/acme/app#x",
      "https://gitlab.com/acme/app",
      "https://github.com/-bad/app",
    ]) {
      expect(isCanonicalGitHubUrl(value), value).toBe(false);
    }
  });
});

describe("projectSetupHelpers requirements and payloads", () => {
  it("requires ready inspection, branch, category, scanner, and timeout for create", () => {
    const state = createSetupState();
    expect(getSetupMissingRequirements(state, { mode: "create" })).toEqual([
      MISSING_REQUIREMENTS.NAME,
      MISSING_REQUIREMENTS.REPO_URL,
      MISSING_REQUIREMENTS.CATEGORY,
    ]);

    const blank = createSetupState();
    const inspected = reduce(
      applyInspectionResult(
        {
          ...blank,
          name: "App",
          name_pristine: false,
          description_pristine: false,
          repository: { ...blank.repository, url: "https://github.com/acme/billing-api" },
        },
        READY_PUBLIC,
        { mode: "create" }
      ),
      { type: "SET_SCAN_FIELD", field: "scan_timeout_minutes", value: 200 },
      { type: "TOGGLE_SCANNER", scanner: "bandit" },
      { type: "TOGGLE_SCANNER", scanner: "ai-app" },
      { type: "TOGGLE_SCANNER", scanner: "detect-secrets" },
      { type: "TOGGLE_SCANNER", scanner: "safety" }
    );
    expect(
      getSetupMissingRequirements(inspected, { mode: "create", inspectionState: READY_PUBLIC })
    ).toEqual([MISSING_REQUIREMENTS.SCANNERS, MISSING_REQUIREMENTS.TIMEOUT]);
    expect(
      getSetupMissingRequirements(
        {
          ...state,
          name: "App",
          category: "web_application",
          repository: { ...state.repository, url: "https://github.com/acme/app" },
        },
        { mode: "create", inspectionState: { status: "checking" } }
      )
    ).toEqual([MISSING_REQUIREMENTS.REPO_CHECK]);
  });

  it("blocks create for empty repositories and invalid custom categories", () => {
    const empty = {
      status: "ready",
      result: { ...READY_PUBLIC.result, default_branch: null, branches: [] },
    };
    const state = reduce(
      { ...createSetupState(), name: "App" },
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/empty" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "x".repeat(51) }
    );
    const missing = getSetupMissingRequirements(state, {
      mode: "create",
      inspectionState: empty,
    });
    expect(missing).toContain(EMPTY_REPOSITORY_MESSAGE);
    expect(missing).toContain(
      "Custom category must be 1-50 characters without control characters."
    );
  });

  it("allows metadata-only edit without inspection but requires inspection for URL or branch changes", () => {
    const edit = createSetupState(PROJECT);
    expect(getSetupMissingRequirements(edit, { mode: "edit", project: PROJECT })).toEqual([]);

    const changedUrl = reduce(edit, {
      type: "SET_REPOSITORY_URL",
      value: "https://github.com/acme/new",
    });
    expect(
      getSetupMissingRequirements(changedUrl, {
        mode: "edit",
        project: PROJECT,
        inspectionState: { status: "checking" },
      })
    ).toContain(MISSING_REQUIREMENTS.REPO_CHECK);

    const changedBranch = reduce(edit, { type: "SET_BRANCH", value: "dev" });
    expect(
      getSetupMissingRequirements(changedBranch, {
        mode: "edit",
        project: PROJECT,
        inspectionState: READY_PUBLIC,
      })
    ).toEqual([]);
  });

  it("requires a verified explicit token for replacement and checks connection eligibility", () => {
    let edit = reduce(createSetupState(PROJECT), {
      type: "SET_CREDENTIAL_ACTION",
      action: "replace_token",
    });
    expect(getSetupMissingRequirements(edit, { mode: "edit", project: PROJECT })).toContain(
      "Enter an access token."
    );
    edit = reduce(edit, { type: "SET_TOKEN", value: "new-token" });
    expect(getSetupMissingRequirements(edit, { mode: "edit", project: PROJECT })).toContain(
      MISSING_REQUIREMENTS.TOKEN_CHECK
    );
    edit = reduce(edit, { type: "BEGIN_TOKEN_CHECK", edit: true }, { type: "TOKEN_VERIFIED" });
    expect(
      getSetupMissingRequirements(edit, {
        mode: "edit",
        project: PROJECT,
        inspectionState: {
          status: "ready",
          result: { ...READY_PUBLIC.result, credential_used: "explicit_token" },
        },
      })
    ).toEqual([]);

    const useConnection = reduce(createSetupState(PROJECT), {
      type: "SET_CREDENTIAL_ACTION",
      action: "use_connection",
    });
    expect(
      getSetupMissingRequirements(useConnection, {
        mode: "edit",
        project: PROJECT,
        githubState: "disconnected",
      })
    ).toContain("Connect GitHub before using the GitHub connection.");

    const nonGithub = reduce(
      createSetupState({
        ...PROJECT,
        repository: { ...PROJECT.repository, url: "https://gitlab.com/acme/app" },
      }),
      { type: "SET_CREDENTIAL_ACTION", action: "use_connection" }
    );
    expect(
      getSetupMissingRequirements(nonGithub, {
        mode: "edit",
        project: {
          ...PROJECT,
          repository: { ...PROJECT.repository, url: "https://gitlab.com/acme/app" },
        },
        githubState: "connected",
      })
    ).toContain(
      "GitHub connection can only be used with https://github.com/owner/repo repositories."
    );
  });

  it("builds a create payload with top-level token or connection fields and only functional inputs", () => {
    const blank = createSetupState();
    let state = applyInspectionResult(
      {
        ...blank,
        name: "Billing",
        name_pristine: false,
        repository: { ...blank.repository, url: "https://github.com/acme/billing-api" },
      },
      READY_PUBLIC,
      { mode: "create" }
    );
    let payload = buildProjectPayload(state, { mode: "create", inspectionState: READY_PUBLIC });
    expect(payload).toEqual({
      name: "Billing",
      description: "Billing API",
      category: "api_service",
      custom_category: null,
      priority: "medium",
      tags: [],
      repository: { url: "https://github.com/acme/billing-api", branch: "main" },
      scan_config: {
        scan_mode: "repository",
        enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
        auto_scan_on_push: false,
        scan_timeout_minutes: 60,
        dast_target_url: null,
        dast_authorized: false,
        host_audit_enabled: false,
      },
    });
    expect(payload.repository.access_token).toBeUndefined();

    state = reduce(
      state,
      { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/private" },
      { type: "SET_BRANCH", value: "main" },
      { type: "SET_CATEGORY", category: "other", custom_category: "" },
      { type: "SET_CUSTOM_CATEGORY", value: "  Internal   Tools  " },
      { type: "SET_TOKEN", value: "  explicit-token  " },
      { type: "BEGIN_TOKEN_CHECK", edit: false },
      { type: "TOKEN_VERIFIED" }
    );
    const privateReady = {
      status: "ready",
      result: { ...READY_PUBLIC.result, visibility: "private", credential_used: "explicit_token" },
    };
    payload = buildProjectPayload(state, { mode: "create", inspectionState: privateReady });
    expect(payload.access_token).toBe("explicit-token");
    expect(payload.use_github_connection).toBeUndefined();
    expect(payload.custom_category).toBe("Internal Tools");
    expect(payload).not.toHaveProperty("status");
    expect(payload.scan_config).not.toHaveProperty("scan_schedule");

    const connectionState = reduce(state, { type: "SET_CREDENTIAL_ACTION", action: "keep" });
    const connectionPayload = buildProjectPayload(connectionState, {
      mode: "create",
      inspectionState: READY_PRIVATE_CONNECTION,
    });
    expect(connectionPayload.use_github_connection).toBe(true);
    expect(connectionPayload.access_token).toBeUndefined();
  });

  it("builds minimal edit payloads for metadata-only, credential, and URL/branch changes", () => {
    const edit = createSetupState(PROJECT);
    let payload = buildProjectPayload(edit, { mode: "edit", project: PROJECT });
    expect(payload).toEqual({
      name: "Saved Project",
      description: "Saved description",
      category: "web_application",
      custom_category: null,
      priority: "high",
      status: "active",
      tags: ["prod"],
      scan_config: {
        scan_mode: "repository",
        enabled_scanners: ["bandit", "ai-app", "detect-secrets", "safety"],
        auto_scan_on_push: true,
        scan_timeout_minutes: 45,
        dast_target_url: null,
        dast_authorized: false,
        host_audit_enabled: false,
      },
    });
    expect(payload).not.toHaveProperty("repository");
    expect(payload).not.toHaveProperty("access_token");
    expect(payload).not.toHaveProperty("clear_credential");

    payload = buildProjectPayload(
      reduce(edit, { type: "SET_CREDENTIAL_ACTION", action: "remove_token" }),
      { mode: "edit", project: PROJECT }
    );
    expect(payload.clear_credential).toBe(true);
    expect(payload).not.toHaveProperty("repository");

    payload = buildProjectPayload(
      reduce(
        edit,
        { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/new" },
        { type: "SET_BRANCH", value: "dev" }
      ),
      { mode: "edit", project: PROJECT, inspectionState: READY_PUBLIC }
    );
    expect(payload.repository).toEqual({ url: "https://github.com/acme/new", branch: "dev" });
    expect(payload).not.toHaveProperty("clear_credential");

    const connectionEdit = buildProjectPayload(
      reduce(
        edit,
        { type: "SET_REPOSITORY_URL", value: "https://github.com/acme/private" },
        { type: "SET_BRANCH", value: "main" }
      ),
      {
        mode: "edit",
        project: PROJECT,
        inspectionState: READY_PRIVATE_CONNECTION,
      }
    );
    expect(connectionEdit.repository).toEqual({
      url: "https://github.com/acme/private",
      branch: "main",
    });
    expect(connectionEdit.use_github_connection).toBe(true);
  });

  it("describes summary access states and repository names honestly", () => {
    expect(getSummaryAccessLabel({ url: "", inspectionState: { status: "idle" } })).toBe(
      "Not selected"
    );
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: { status: "checking" },
      })
    ).toBe("Checking");
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: { status: "credential_required" },
      })
    ).toBe("Token required");
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: { status: "unreachable" },
      })
    ).toBe("Unreachable");
    expect(
      getSummaryAccessLabel({ url: "https://github.com/a/b", inspectionState: READY_PUBLIC })
    ).toBe("Public");
    expect(
      getSummaryAccessLabel({
        url: "https://github.com/a/b",
        inspectionState: READY_PRIVATE_CONNECTION,
      })
    ).toBe("Private");
    expect(getSummaryRepositoryName(READY_PUBLIC)).toBe("acme/billing-api");
    expect(getSummaryRepositoryName({ status: "checking" })).toBe("Not selected");
    expect(getSummaryCategoryLabel(createSetupState())).toBe("Not selected");
    expect(getSummaryCategoryLabel(createSetupState(PROJECT))).toBe("Web Application");
    expect(
      getSummaryCategoryLabel(
        createSetupState({ ...PROJECT, category: "other", custom_category: "Internal Tools" })
      )
    ).toBe("Internal Tools");
    expect(URL_CHANGE_CREDENTIAL_WARNING).toContain("clears the saved token or GitHub connection");
  });
});
