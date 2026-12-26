import {
  DAST_SCANNER_VALUES,
  HOST_AUDIT_SCANNER_VALUES,
  PROJECT_DEFAULT_DAST_SCANNERS,
  PROJECT_DEFAULT_SCANNERS,
  PROJECT_SCAN_MODES,
  normalizeProjectScannersForMode,
  scannerAllowedForMode,
} from "../../utils/scanTypes";
import {
  CUSTOM_CATEGORY_SELECT_VALUE,
  categoryLabelForValue,
  validateCustomCategory,
} from "../../utils/projectCategory";

export const EMPTY_REPOSITORY_MESSAGE =
  "This repository has no branches yet. Push a commit before creating a project.";
export const URL_CHANGE_CREDENTIAL_WARNING =
  "Changing the repository URL clears the saved token or GitHub connection unless a new credential is verified before saving.";
export const MISSING_REQUIREMENTS = {
  NAME: "Project name is required.",
  REPO_URL: "Repository URL is required.",
  REPO_CHECK: "Repository must be checked successfully.",
  BRANCH: "Choose a branch.",
  CATEGORY: "Choose a category.",
  SCANNERS: "Enable at least one scanner.",
  DAST_SCANNER: "Select at least one DAST scanner (Nuclei or OWASP ZAP).",
  TIMEOUT: "Scan timeout must be between 5 and 180 minutes.",
  DAST_TARGET: "Enter a public http(s) web app URL for the authorized target.",
  DAST_AUTHORIZATION:
    "Confirm you own the target or have explicit permission to test it before running DAST.",
  HOST_AUDIT: "Confirm the Lynis host-audit opt-in to run Lynis, or uncheck Lynis.",
  TOKEN_REQUIRED: "Enter an access token.",
  TOKEN_CHECK: "Check the access token before saving.",
};

export function inferProjectScanMode(project) {
  const explicit = project?.scan_config?.scan_mode;
  if (PROJECT_SCAN_MODES.some((mode) => mode.value === explicit)) return explicit;
  if (project && !project.repository) return "live";
  const scanners = project?.scan_config?.enabled_scanners || [];
  if (
    project?.scan_config?.dast_target_url ||
    scanners.some(
      (scanner) =>
        DAST_SCANNER_VALUES.includes(scanner) || HOST_AUDIT_SCANNER_VALUES.includes(scanner)
    )
  ) {
    return "full_assessment";
  }
  return "repository";
}

export function getScanModeMeta(scanMode) {
  return PROJECT_SCAN_MODES.find((mode) => mode.value === scanMode) || PROJECT_SCAN_MODES[0];
}

export function isValidDastTargetUrl(value) {
  const raw = String(value || "").trim();
  if (!raw) return false;
  for (const ch of raw) {
    const code = ch.charCodeAt(0);
    if (/\s/.test(ch) || code < 0x20 || code === 0x7f) return false;
  }
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    return false;
  }
  return (
    ["http:", "https:"].includes(parsed.protocol) &&
    Boolean(parsed.hostname) &&
    !parsed.username &&
    !parsed.password
  );
}

const SCAN_TIMEOUT_MIN = 5;
const SCAN_TIMEOUT_MAX = 180;
const GITHUB_SEGMENT = /^[A-Za-z0-9._-]+$/;

export function isCanonicalGitHubUrl(url) {
  const raw = typeof url === "string" ? url.trim() : "";
  if (!raw) return false;
  const authorityMatch = /^https:\/\/([^/?#]+)(\/[^?#]*)?$/i.exec(raw);
  if (!authorityMatch || authorityMatch[1].toLowerCase() !== "github.com") return false;
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    return false;
  }
  if (parsed.protocol !== "https:" || parsed.hostname.toLowerCase() !== "github.com") return false;
  if (parsed.username || parsed.password || parsed.port || parsed.search || parsed.hash)
    return false;
  const path = parsed.pathname.replace(/\/+$/, "");
  if (!path.startsWith("/")) return false;
  const parts = path.slice(1).split("/");
  if (parts.length !== 2) return false;
  let [owner, repo] = parts;
  try {
    owner = decodeURIComponent(owner);
    repo = decodeURIComponent(repo);
  } catch {
    return false;
  }
  if (repo.endsWith(".git")) repo = repo.slice(0, -4);
  if (!owner || !repo || owner === "." || owner === ".." || repo === "." || repo === "..") {
    return false;
  }
  if (!GITHUB_SEGMENT.test(owner) || !GITHUB_SEGMENT.test(repo)) return false;
  if (owner.startsWith("-") || repo.startsWith("-")) return false;
  return true;
}

export function humanizeRepositoryName(value) {
  const base = String(value || "")
    .trim()
    .split("/")
    .pop()
    .replace(/\.git$/i, "")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2");
  const words = base.split(/[-_.\s]+/).filter(Boolean);
  if (!words.length) return "";
  return words.map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()).join(" ");
}

export function repositoryUrlFromGitHubItem(item) {
  const htmlUrl = typeof item?.html_url === "string" ? item.html_url.trim() : "";
  if (htmlUrl) return htmlUrl;
  const fullName = typeof item?.full_name === "string" ? item.full_name.trim() : "";
  return fullName ? `https://github.com/${fullName}` : "";
}

export function createSetupState(project = null) {
  const repository = project?.repository || {};
  const source = repository.credential_source || "none";
  const rawUrl = project ? repository.url || project.repository_url || "" : "";
  const savedBranch = project ? repository.branch || "main" : "";
  const scanMode = inferProjectScanMode(project);
  const savedScanners = project?.scan_config?.enabled_scanners;
  return {
    name: project?.name || "",
    description: project?.description || "",
    category: project ? project.category || "other" : "",
    custom_category: project?.custom_category || "",
    custom_category_active: Boolean(project?.custom_category),
    priority: project?.priority || "medium",
    status: project?.status || "active",
    tags: [...(project?.tags || [])],
    repository: {
      url: rawUrl,
      branch: savedBranch,
      access_token: "",
    },
    scan_config: {
      scan_mode: scanMode,
      enabled_scanners: project
        ? normalizeProjectScannersForMode(savedScanners, scanMode)
        : [...PROJECT_DEFAULT_SCANNERS],
      auto_scan_on_push: Boolean(project?.scan_config?.auto_scan_on_push),
      scan_timeout_minutes:
        typeof project?.scan_config?.scan_timeout_minutes === "number"
          ? project.scan_config.scan_timeout_minutes
          : 60,
      dast_target_url: project?.scan_config?.dast_target_url || "",
      dast_authorized: Boolean(project?.scan_config?.dast_authorized),
      host_audit_enabled: Boolean(project?.scan_config?.host_audit_enabled),
    },
    name_pristine: !project,
    description_pristine: !project,
    category_touched: Boolean(project),
    suggestion_reason: "",
    has_saved_token: Boolean(repository.has_saved_token || source === "token"),
    credential_source: source,
    credential_action: "keep",
    token_verified: false,
    original_repository: {
      url: rawUrl,
      branch: savedBranch,
    },
    original_credential_source: source,
  };
}

export function setupFormReducer(state, action) {
  switch (action.type) {
    case "SET_FIELD": {
      if (action.field === "name") {
        return { ...state, name: action.value, name_pristine: false };
      }
      if (action.field === "description") {
        return { ...state, description: action.value, description_pristine: false };
      }
      if (action.field === "priority" || action.field === "status") {
        return { ...state, [action.field]: action.value };
      }
      return state;
    }
    case "SET_REPOSITORY_URL": {
      const next = {
        ...state,
        repository: { ...state.repository, url: action.value, branch: "", access_token: "" },
        credential_action: "keep",
        token_verified: false,
      };
      if (state.name_pristine) next.name = "";
      if (state.description_pristine) next.description = "";
      if (!state.category_touched) {
        next.category = "";
        next.custom_category = "";
        next.custom_category_active = false;
        next.suggestion_reason = "";
      }
      return next;
    }
    case "SET_BRANCH":
      return { ...state, repository: { ...state.repository, branch: action.value } };
    case "SET_TOKEN":
      return {
        ...state,
        repository: { ...state.repository, access_token: action.value },
        token_verified: false,
      };
    case "SET_CATEGORY":
      if (action.category === CUSTOM_CATEGORY_SELECT_VALUE) {
        return {
          ...state,
          category: "other",
          custom_category: "",
          custom_category_active: true,
          category_touched: true,
          suggestion_reason: "",
        };
      }
      return {
        ...state,
        category: action.category,
        custom_category: action.category === "other" ? action.custom_category || "" : "",
        custom_category_active: false,
        category_touched: true,
        suggestion_reason: "",
      };
    case "SET_CUSTOM_CATEGORY":
      return {
        ...state,
        category: "other",
        custom_category: action.value,
        custom_category_active: true,
        category_touched: true,
        suggestion_reason: "",
      };
    case "TOUCH_CATEGORY":
      return { ...state, category_touched: true, suggestion_reason: "" };
    case "APPLY_SUGGESTION": {
      const suggestion = action.suggestion;
      if (!suggestion) return state;
      const custom = suggestion.category === "other" ? suggestion.custom_category || "" : "";
      return {
        ...state,
        category: suggestion.category || "other",
        custom_category: custom,
        custom_category_active: Boolean(custom),
        category_touched: true,
        suggestion_reason: suggestion.reason || "",
      };
    }
    case "APPLY_INSPECTION":
      return applyInspectionResult(state, action.inspection, { mode: action.mode });
    case "SET_CREDENTIAL_ACTION":
      return {
        ...state,
        credential_action: action.action,
        repository: { ...state.repository, access_token: "" },
        token_verified: false,
      };
    case "BEGIN_TOKEN_CHECK":
      return {
        ...state,
        credential_action: action.edit ? "replace_token" : state.credential_action,
        token_verified: false,
      };
    case "TOKEN_VERIFIED":
      return { ...state, token_verified: true };
    case "SET_SCAN_MODE": {
      const nextMode = action.mode;
      if (!PROJECT_SCAN_MODES.some((mode) => mode.value === nextMode)) return state;
      const current = state.scan_config;
      const currentMode = current.scan_mode || "repository";
      let enabled = (current.enabled_scanners || []).filter((scanner) =>
        scannerAllowedForMode(scanner, nextMode)
      );
      if (nextMode === "repository") {
        if (enabled.length === 0) enabled = [...PROJECT_DEFAULT_SCANNERS];
      } else if (nextMode === "live") {
        if (enabled.length === 0) enabled = [...PROJECT_DEFAULT_DAST_SCANNERS];
      } else {
        if (!enabled.some((scanner) => scannerAllowedForMode(scanner, "repository"))) {
          enabled = [
            ...new Set([...enabled, ...(currentMode === "live" ? PROJECT_DEFAULT_SCANNERS : [])]),
          ];
        }
        if (!enabled.some((scanner) => DAST_SCANNER_VALUES.includes(scanner))) {
          enabled = [...new Set([...enabled, ...PROJECT_DEFAULT_DAST_SCANNERS])];
        }
      }
      return {
        ...state,
        scan_config: {
          ...current,
          scan_mode: nextMode,
          enabled_scanners: enabled,
          dast_authorized: nextMode === currentMode ? Boolean(current.dast_authorized) : false,
          host_audit_enabled:
            nextMode === "full_assessment" ? Boolean(current.host_audit_enabled) : false,
        },
      };
    }
    case "TOGGLE_SCANNER": {
      const selected = state.scan_config.enabled_scanners;
      const enabled_scanners = selected.includes(action.scanner)
        ? selected.filter((scanner) => scanner !== action.scanner)
        : [...selected, action.scanner];
      const scan_config = { ...state.scan_config, enabled_scanners };
      if (action.scanner === "lynis" && !enabled_scanners.includes("lynis")) {
        scan_config.host_audit_enabled = false;
      }
      return { ...state, scan_config };
    }
    case "SET_SCAN_FIELD": {
      const current = state.scan_config;
      if (action.field === "dast_target_url" && action.value !== current.dast_target_url) {
        return {
          ...state,
          scan_config: {
            ...current,
            dast_target_url: action.value,
            dast_authorized: false,
          },
        };
      }
      return {
        ...state,
        scan_config: { ...current, [action.field]: action.value },
      };
    }
    case "ADD_TAG": {
      const tag = String(action.tag || "").trim();
      if (!tag || state.tags.includes(tag)) return state;
      return { ...state, tags: [...state.tags, tag] };
    }
    case "REMOVE_TAG":
      return { ...state, tags: state.tags.filter((tag) => tag !== action.tag) };
    case "MARK_SAVED": {
      const saved = action.project || {};
      const repository = saved.repository || {};
      const savedUrl = repository.url ?? state.repository.url;
      const savedBranch = repository.branch ?? state.repository.branch;
      const savedSource = repository.credential_source ?? state.credential_source ?? "none";
      const savedScanConfig = saved.scan_config;
      const savedMode = savedScanConfig?.scan_mode || state.scan_config.scan_mode || "repository";
      return {
        ...state,
        repository: { ...state.repository, url: savedUrl, branch: savedBranch, access_token: "" },
        scan_config: savedScanConfig
          ? {
              scan_mode: savedMode,
              enabled_scanners: normalizeProjectScannersForMode(
                savedScanConfig.enabled_scanners,
                savedMode
              ),
              auto_scan_on_push: Boolean(savedScanConfig.auto_scan_on_push),
              scan_timeout_minutes:
                typeof savedScanConfig.scan_timeout_minutes === "number"
                  ? savedScanConfig.scan_timeout_minutes
                  : state.scan_config.scan_timeout_minutes,
              dast_target_url: savedScanConfig.dast_target_url || "",
              dast_authorized: Boolean(savedScanConfig.dast_authorized),
              host_audit_enabled: Boolean(savedScanConfig.host_audit_enabled),
            }
          : { ...state.scan_config, scan_mode: savedMode },
        has_saved_token: Boolean(repository.has_saved_token ?? savedSource === "token"),
        credential_source: savedSource,
        credential_action: "keep",
        token_verified: false,
        name_pristine: false,
        description_pristine: false,
        category_touched: true,
        original_repository: { url: savedUrl, branch: savedBranch },
        original_credential_source: savedSource,
      };
    }
    default:
      return state;
  }
}

export function applyInspectionResult(state, inspection, { mode = "create" } = {}) {
  if (!inspection || inspection.status !== "ready" || !inspection.result) return state;
  const result = inspection.result;
  const branches = Array.isArray(result.branches) ? result.branches : [];
  const current = state.repository.branch;
  let branch = "";
  if (branches.length > 0) {
    if (current && branches.includes(current)) branch = current;
    else if (result.branches_truncated && current) branch = current;
    else if (result.default_branch && branches.includes(result.default_branch)) {
      branch = result.default_branch;
    } else branch = branches[0] || "";
  }
  const next = {
    ...state,
    repository: { ...state.repository, branch },
  };
  if (mode !== "create") return next;

  const repository = result.repository || {};
  const repoName =
    repository.name ||
    (typeof repository.full_name === "string" ? repository.full_name.split("/").pop() : "");
  if (next.name_pristine) {
    next.name = repoName ? humanizeRepositoryName(repoName) : "";
  }
  if (next.description_pristine) {
    next.description = repository.description || "";
  }
  if (!next.category_touched && result.category_suggestion) {
    const suggestion = result.category_suggestion;
    const custom = suggestion.category === "other" ? suggestion.custom_category || "" : "";
    next.category = suggestion.category || "";
    next.custom_category = custom;
    next.custom_category_active = Boolean(custom);
    next.suggestion_reason = suggestion.reason || "";
  }
  return next;
}

export function getEditCategorySuggestion(state, suggestion) {
  if (!suggestion || !suggestion.category) return null;
  const sameCategory = state.category === suggestion.category;
  if (!sameCategory) return suggestion;
  if (suggestion.category !== "other") return null;
  const suggestedCustom = suggestion.custom_category || "";
  const currentCustom = state.custom_category_active ? state.custom_category.trim() : "";
  return suggestedCustom === currentCustom ? null : suggestion;
}

function repositoryUrlChanged(state, project) {
  const original = (project?.repository?.url || project?.repository_url || "").trim();
  return state.repository.url.trim() !== original;
}

function repositoryBranchChanged(state, project) {
  const original = project?.repository?.branch || "main";
  return (state.repository.branch || "") !== original;
}

export function getSetupMissingRequirements(
  state,
  { mode = "create", project = null, inspectionState = null, githubState = "unconfigured" } = {}
) {
  const missing = [];
  const status = inspectionState?.status || "idle";
  const result = inspectionState?.result || null;
  const url = state.repository.url.trim();
  const scanMode = state.scan_config.scan_mode || "repository";
  const requiresRepository = scanMode !== "live";
  const requiresDast = scanMode !== "repository";

  if (!state.name.trim()) missing.push(MISSING_REQUIREMENTS.NAME);

  if (requiresRepository) {
    if (!url) missing.push(MISSING_REQUIREMENTS.REPO_URL);

    const urlChanged = mode === "edit" && repositoryUrlChanged(state, project);
    const branchChanged = mode === "edit" && repositoryBranchChanged(state, project);
    const requiresInspection = mode === "create" || urlChanged || branchChanged;

    if (requiresInspection && url) {
      if (status !== "ready" || !result) {
        missing.push(MISSING_REQUIREMENTS.REPO_CHECK);
      } else if (!Array.isArray(result.branches) || result.branches.length === 0) {
        missing.push(EMPTY_REPOSITORY_MESSAGE);
      } else if (!state.repository.branch) {
        missing.push(MISSING_REQUIREMENTS.BRANCH);
      }
    }

    const action = state.credential_action || "keep";
    const token = state.repository.access_token.trim();
    if (mode === "edit" && action === "replace_token") {
      if (!token) missing.push(MISSING_REQUIREMENTS.TOKEN_REQUIRED);
      else if (
        !state.token_verified ||
        status !== "ready" ||
        result?.credential_used !== "explicit_token"
      ) {
        missing.push(MISSING_REQUIREMENTS.TOKEN_CHECK);
      }
    }
    if (
      mode === "create" &&
      token &&
      result?.credential_used === "explicit_token" &&
      !state.token_verified
    ) {
      missing.push(MISSING_REQUIREMENTS.TOKEN_CHECK);
    }
    if (mode === "edit" && action === "use_connection") {
      if (githubState !== "connected") {
        missing.push("Connect GitHub before using the GitHub connection.");
      } else if (!isCanonicalGitHubUrl(url)) {
        missing.push(
          "GitHub connection can only be used with https://github.com/owner/repo repositories."
        );
      }
    }
  }

  if (!state.category) {
    missing.push(MISSING_REQUIREMENTS.CATEGORY);
  } else if (state.category === "other" && state.custom_category_active) {
    const validation = validateCustomCategory(state.custom_category);
    if (validation.error) missing.push(validation.error);
  }

  const selectedScanners = Array.isArray(state.scan_config.enabled_scanners)
    ? state.scan_config.enabled_scanners.filter((scanner) =>
        scannerAllowedForMode(scanner, scanMode)
      )
    : [];
  if (selectedScanners.length === 0) {
    missing.push(MISSING_REQUIREMENTS.SCANNERS);
  }
  const timeout = Number(state.scan_config.scan_timeout_minutes);
  if (!Number.isFinite(timeout) || timeout < SCAN_TIMEOUT_MIN || timeout > SCAN_TIMEOUT_MAX) {
    missing.push(MISSING_REQUIREMENTS.TIMEOUT);
  }
  if (requiresDast) {
    if (!selectedScanners.some((scanner) => DAST_SCANNER_VALUES.includes(scanner))) {
      missing.push(MISSING_REQUIREMENTS.DAST_SCANNER);
    }
    if (!isValidDastTargetUrl(state.scan_config.dast_target_url)) {
      missing.push(MISSING_REQUIREMENTS.DAST_TARGET);
    }
    if (!state.scan_config.dast_authorized) {
      missing.push(MISSING_REQUIREMENTS.DAST_AUTHORIZATION);
    }
  }
  if (
    scanMode === "full_assessment" &&
    selectedScanners.includes("lynis") &&
    !state.scan_config.host_audit_enabled
  ) {
    missing.push(MISSING_REQUIREMENTS.HOST_AUDIT);
  }
  return missing;
}

export function buildProjectPayload(
  state,
  { mode = "create", project = null, inspectionState = null } = {}
) {
  const url = state.repository.url.trim();
  const branch = state.repository.branch || "";
  const token = state.repository.access_token.trim();
  const category = state.category || "other";
  const custom =
    category === "other" && state.custom_category_active
      ? validateCustomCategory(state.custom_category).value
      : null;
  const scanMode = state.scan_config.scan_mode || "repository";
  const requiresRepository = scanMode !== "live";
  const requiresDast = scanMode !== "repository";
  const enabledScanners = normalizeProjectScannersForMode(
    state.scan_config.enabled_scanners,
    scanMode
  );
  const scanConfig = {
    scan_mode: scanMode,
    enabled_scanners: enabledScanners,
    auto_scan_on_push: requiresRepository && Boolean(state.scan_config.auto_scan_on_push),
    scan_timeout_minutes: Number(state.scan_config.scan_timeout_minutes),
    dast_target_url: requiresDast
      ? String(state.scan_config.dast_target_url || "").trim() || null
      : null,
    dast_authorized: requiresDast ? Boolean(state.scan_config.dast_authorized) : false,
    host_audit_enabled:
      scanMode === "full_assessment" &&
      enabledScanners.includes("lynis") &&
      Boolean(state.scan_config.host_audit_enabled),
  };
  const metadata = {
    name: state.name.trim(),
    description: state.description.trim() || null,
    category,
    custom_category: custom,
    priority: state.priority,
    tags: [...state.tags],
    scan_config: scanConfig,
  };
  const result = inspectionState?.result || null;

  if (mode === "create") {
    if (!requiresRepository) {
      return { ...metadata };
    }
    const payload = { ...metadata, repository: { url, branch } };
    if (token && state.token_verified) payload.access_token = token;
    else if (result?.credential_used === "github_connection") {
      payload.use_github_connection = true;
    }
    return payload;
  }

  const payload = { ...metadata, status: state.status };
  if (!requiresRepository) {
    payload.repository = null;
    return payload;
  }
  const urlChanged = repositoryUrlChanged(state, project);
  const branchChanged = repositoryBranchChanged(state, project);
  if (urlChanged || branchChanged) {
    payload.repository = { url, branch };
  }
  const action = state.credential_action || "keep";
  if (action === "remove_token") {
    payload.clear_credential = true;
  } else if (action === "use_connection") {
    payload.use_github_connection = true;
  } else if (action === "replace_token") {
    if (token) payload.access_token = token;
  } else if (urlChanged && token && state.token_verified) {
    payload.access_token = token;
  } else if (urlChanged && result?.credential_used === "github_connection") {
    payload.use_github_connection = true;
  }
  return payload;
}

export function getSummaryAccessLabel({ url = "", inspectionState = null } = {}) {
  const status = inspectionState?.status || "idle";
  if (!String(url || "").trim() || status === "idle") return "Not selected";
  if (status === "checking") return "Checking";
  if (status === "credential_required") return "Token required";
  if (status === "unreachable" || status === "error") return "Unreachable";
  if (status === "ready") {
    const visibility = inspectionState.result?.visibility;
    if (visibility === "private") return "Private";
    if (visibility === "public") return "Public";
    return "Ready";
  }
  return "Not selected";
}

export function getSummaryRepositoryName(inspectionState = null) {
  if (inspectionState?.status !== "ready") return "Not selected";
  const repository = inspectionState.result?.repository || {};
  return repository.full_name || repository.name || "Repository";
}

export function getSummaryCategoryLabel(state) {
  if (!state.category) return "Not selected";
  return categoryLabelForValue(state.category, state.custom_category);
}
