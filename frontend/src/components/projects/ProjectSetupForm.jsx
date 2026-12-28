import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "@/lib/toast";
import { ArrowPathIcon } from "@heroicons/react/24/outline";
import { Button } from "../ui/StyleComponents";
import { getApiErrorMessage, projectsAPI } from "../../services/api";
import {
  PROJECT_AVAILABLE_SCANNERS,
  PROJECT_SCANNER_CATEGORIES,
  PROJECT_SCAN_MODES,
  scannersForMode,
} from "../../utils/scanTypes";
import {
  BUILT_IN_CATEGORIES,
  CUSTOM_CATEGORY_SELECT_VALUE,
  categoryLabelForValue,
  getCustomCategorySuggestions,
  validateCustomCategory,
} from "../../utils/projectCategory";
import { getGitHubAccessLabel } from "../../utils/githubIntegration";
import { useGitHubIntegration } from "../../hooks/useGitHubIntegration";
import { useRepositoryInspection } from "../../hooks/useRepositoryInspection";
import RepositoryBranchCombobox from "./RepositoryBranchCombobox";
import GitHubRepositoryPicker from "./GitHubRepositoryPicker";
import {
  MISSING_REQUIREMENTS,
  URL_CHANGE_CREDENTIAL_WARNING,
  buildProjectPayload,
  createSetupState,
  getEditCategorySuggestion,
  getSetupMissingRequirements,
  getSummaryAccessLabel,
  getSummaryCategoryLabel,
  getSummaryRepositoryName,
  isCanonicalGitHubUrl,
  repositoryUrlFromGitHubItem,
  setupFormReducer,
} from "./projectSetupHelpers";

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30 aria-[invalid=true]:border-red-500/60";
const LABEL_CLASS = "mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";
const HELP_CLASS = "mt-1 text-xs leading-relaxed text-gray-500";
const SECTION_CLASS = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 sm:p-6";
const GITHUB_TOKEN_HELP =
  "For GitHub, use a fine-grained token with read access to repository contents and metadata, or a classic token with repo access.";
const CREDENTIAL_REQUIRED_COPY =
  "This repository is private or unavailable. Enter an access token to check access.";
const RECONNECT_REQUIRED_COPY =
  "GitHub must be reconnected or a project access token supplied to access this repository.";

const OPTION_CLASS = "cursor-pointer [&>option]:bg-[#0e1011] [&>option]:text-gray-200";

function credentialRequiredMessage(reason) {
  if (reason === "github_reconnect_required") return RECONNECT_REQUIRED_COPY;
  return CREDENTIAL_REQUIRED_COPY;
}

function unreachableMessage(state) {
  switch (state?.reason) {
    case "timeout":
      return "Repository check timed out. Try again.";
    case "network":
      return "Could not reach the repository host. Check the URL and try again.";
    case "rate_limited":
      return "GitHub rate limit reached. Wait a moment and try again.";
    case "provider_unavailable":
      return "The repository host is unavailable right now. Try again.";
    default:
      return state?.error || "Repository could not be reached. Check the URL and try again.";
  }
}

const ProjectSetupForm = ({
  mode = "create",
  project = null,
  onSaved = null,
  embedded = false,
}) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [state, dispatch] = useReducer(setupFormReducer, project, createSetupState);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [tagInput, setTagInput] = useState("");
  const [formError, setFormError] = useState(null);
  const [tokenFieldError, setTokenFieldError] = useState(null);
  const [tokenCheckPending, setTokenCheckPending] = useState(false);
  const [showErrors, setShowErrors] = useState(false);
  const [touched, setTouched] = useState({});
  const [customCategoryTouched, setCustomCategoryTouched] = useState(false);
  const lastAppliedInspectionRef = useRef(null);
  const categorySelectRef = useRef(null);

  const integration = useGitHubIntegration();
  const inspection = useRepositoryInspection({
    repositoryUrl:
      (state.scan_config.scan_mode || "repository") === "live" ? "" : state.repository.url,
    projectId: mode === "edit" ? project?.id || null : null,
  });
  const githubState = integration?.state || "unconfigured";
  const returnTo =
    mode === "edit" && project?.id ? `/project/${project.id}?tab=settings` : "/projects/new";

  const { data: existingProjects } = useQuery({
    queryKey: ["projects", "categorySuggestions"],
    queryFn: () =>
      projectsAPI
        .getProjects({ limit: 100 })
        .then(
          (res) =>
            res?.projects ||
            res?.data?.projects ||
            (Array.isArray(res?.data) ? res.data : null) ||
            (Array.isArray(res) ? res : [])
        ),
    retry: false,
    staleTime: 60000,
  });

  const customCategorySuggestions = useMemo(
    () => getCustomCategorySuggestions(existingProjects || []),
    [existingProjects]
  );

  useEffect(() => {
    if (inspection.state.status !== "ready") {
      lastAppliedInspectionRef.current = null;
      return;
    }
    if (lastAppliedInspectionRef.current === inspection.state) return;
    lastAppliedInspectionRef.current = inspection.state;
    dispatch({ type: "APPLY_INSPECTION", inspection: inspection.state, mode });
  }, [inspection.state, mode]);

  const missing = getSetupMissingRequirements(state, {
    mode,
    project,
    inspectionState: inspection.state,
    githubState,
  });
  const originalUrl = (project?.repository?.url || project?.repository_url || "").trim();
  const urlChanged = mode === "edit" && state.repository.url.trim() !== originalUrl;
  const action = state.credential_action || "keep";
  const inspectionResult = inspection.state.result;
  const inspectionRepository = inspectionResult?.repository || null;
  const isGithubRepo =
    inspection.state.provider === "github" || isCanonicalGitHubUrl(state.repository.url);
  const githubCanUseConnection =
    githubState === "connected" && isCanonicalGitHubUrl(state.repository.url);
  const showTokenField =
    inspection.state.status === "credential_required" ||
    (mode === "edit" && action === "replace_token" && !state.token_verified);
  const showSavedCredential = mode === "edit" && !urlChanged && state.has_saved_token;
  const showConnectionCredential =
    mode === "edit" &&
    !urlChanged &&
    !state.has_saved_token &&
    state.credential_source === "github_connection";
  const credentialError = tokenFieldError || inspection.state.tokenError;
  const customValidation = state.custom_category_active
    ? validateCustomCategory(state.custom_category)
    : { value: null, error: null };
  const showCustomError = (customCategoryTouched || showErrors) && Boolean(customValidation.error);

  const editSuggestion =
    mode === "edit" && inspection.state.status === "ready"
      ? getEditCategorySuggestion(state, inspection.state.result?.category_suggestion)
      : null;
  const editSuggestionLabel = editSuggestion
    ? categoryLabelForValue(editSuggestion.category, editSuggestion.custom_category)
    : "";

  const mutation = useMutation({
    mutationFn: (payload) =>
      mode === "edit"
        ? projectsAPI.updateProject(project.id, payload)
        : projectsAPI.createProject(payload),
    onSuccess: (saved) => {
      setFormError(null);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["project"] });
      queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
      queryClient.invalidateQueries({ queryKey: ["projectTemplates"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-reports"] });
      queryClient.invalidateQueries({ queryKey: ["onboarding"] });
      if (mode === "edit") {
        toast.success("Project updated successfully!");
        dispatch({ type: "MARK_SAVED", project: saved || {} });
        if (saved && project?.id) {
          queryClient.setQueryData(["project", project.id], (current) =>
            current ? { ...current, ...saved } : saved
          );
        }
        onSaved?.(saved);
        return;
      }
      toast.success("Project created successfully!");
      const savedId = saved?.id || saved?._id || saved?.project?.id;
      onSaved?.(saved);
      if (savedId) navigate(`/project/${savedId}`);
    },
    onError: (error) => {
      const message = getApiErrorMessage(error, "Could not save project.");
      setFormError(message);
      toast.error(message);
    },
  });

  const handleSelectRepository = (repository) => {
    const url = repositoryUrlFromGitHubItem(repository);
    if (!url) return;
    dispatch({ type: "SET_REPOSITORY_URL", value: url });
  };

  const handleCheckToken = async () => {
    const token = state.repository.access_token.trim();
    if (!token) {
      setTokenFieldError(MISSING_REQUIREMENTS.TOKEN_REQUIRED);
      return;
    }
    setTokenFieldError(null);
    dispatch({ type: "BEGIN_TOKEN_CHECK", edit: mode === "edit" });
    setTokenCheckPending(true);
    try {
      const result = await inspection.checkWithToken(token);
      if (result?.status === "ready" && result.credential_used === "explicit_token") {
        dispatch({ type: "TOKEN_VERIFIED" });
      }
    } finally {
      setTokenCheckPending(false);
    }
  };

  const addTag = () => {
    const tag = tagInput.trim();
    if (!tag) return;
    dispatch({ type: "ADD_TAG", tag });
    setTagInput("");
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    setShowErrors(true);
    if (missing.length > 0) return;
    const payload = buildProjectPayload(state, {
      mode,
      project,
      inspectionState: inspection.state,
    });
    mutation.mutate(payload);
  };

  const nameMissing = missing.includes(MISSING_REQUIREMENTS.NAME);
  const nameInvalid = nameMissing && Boolean(touched.name || showErrors);
  const scanMode = state.scan_config.scan_mode || "repository";
  const requiresRepository = scanMode !== "live";
  const requiresDast = scanMode !== "repository";
  const visibleScanners = scannersForMode(scanMode);
  const urlMissing = missing.includes(MISSING_REQUIREMENTS.REPO_URL);
  const urlInvalid = urlMissing && Boolean(touched.repositoryUrl || showErrors);
  const timeoutMissing = missing.includes(MISSING_REQUIREMENTS.TIMEOUT);
  const dastTargetMissing = missing.includes(MISSING_REQUIREMENTS.DAST_TARGET);
  const dastAuthMissing = missing.includes(MISSING_REQUIREMENTS.DAST_AUTHORIZATION);
  const dastScannerMissing = missing.includes(MISSING_REQUIREMENTS.DAST_SCANNER);
  const hostAuditMissing = missing.includes(MISSING_REQUIREMENTS.HOST_AUDIT);
  const dastSelected =
    state.scan_config.enabled_scanners.includes("nuclei") ||
    state.scan_config.enabled_scanners.includes("zap");
  const lynisSelected = state.scan_config.enabled_scanners.includes("lynis");

  return (
    <form
      noValidate
      onSubmit={handleSubmit}
      className={
        embedded
          ? "space-y-6"
          : "grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px]"
      }
    >
      <div className="min-w-0 space-y-6">
        <section className={SECTION_CLASS} aria-labelledby="scan-mode-heading">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">01</p>
          <h2 id="scan-mode-heading" className="mt-1 font-display text-2xl text-white">
            Scan mode
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-500">
            Choose what ONYX should assess. Repository Scans never contact a running app; Live
            Application Scans require only an authorized target URL.
          </p>
          <fieldset className="mt-5">
            <legend className="sr-only">Scan mode</legend>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
              {PROJECT_SCAN_MODES.map((option) => {
                const checked = scanMode === option.value;
                return (
                  <label
                    key={option.value}
                    htmlFor={`scan-mode-${option.value}`}
                    className={`cursor-pointer rounded-onyx border p-3.5 transition-colors ${
                      checked
                        ? "border-brass-500/45 bg-brass-500/[0.06]"
                        : "border-gray-800 bg-[#0b0c0d] hover:border-gray-700"
                    }`}
                  >
                    <span className="flex items-start gap-2.5">
                      <input
                        id={`scan-mode-${option.value}`}
                        type="radio"
                        name="scan-mode"
                        value={option.value}
                        checked={checked}
                        aria-describedby={`scan-mode-${option.value}-help`}
                        onChange={() => dispatch({ type: "SET_SCAN_MODE", mode: option.value })}
                        className="mt-0.5 h-4 w-4 border-gray-700 bg-[#0b0c0d] text-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                      />
                      <span className="min-w-0">
                        <span className="block text-sm font-medium text-white">{option.label}</span>
                        <span
                          id={`scan-mode-${option.value}-help`}
                          className="mt-1 block text-xs leading-relaxed text-gray-500"
                        >
                          {option.description}
                        </span>
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>
        </section>

        {requiresRepository && (
          <section className={SECTION_CLASS} aria-labelledby="source-heading">
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">02</p>
            <h2 id="source-heading" className="mt-1 font-display text-2xl text-white">
              Source
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-gray-500">
              Choose a connected GitHub repository or enter a repository URL to check access.
            </p>

            <div className="mt-5 space-y-3">
              <h3 className="text-sm font-medium text-white">Connected GitHub repository</h3>
              <GitHubRepositoryPicker
                integration={integration}
                onSelect={handleSelectRepository}
                returnTo={returnTo}
                selectedUrl={state.repository.url}
              />
            </div>

            <div className="mt-5 border-t border-gray-800/80 pt-5">
              <label htmlFor="repository-url" className={LABEL_CLASS}>
                Repository URL
              </label>
              <input
                id="repository-url"
                type="url"
                value={state.repository.url}
                onChange={(event) =>
                  dispatch({ type: "SET_REPOSITORY_URL", value: event.target.value })
                }
                onBlur={() => setTouched((prev) => ({ ...prev, repositoryUrl: true }))}
                placeholder="https://github.com/org/repo"
                autoComplete="off"
                spellCheck={false}
                aria-invalid={urlInvalid ? "true" : undefined}
                aria-describedby={urlInvalid ? "repository-url-error" : undefined}
                className={INPUT_CLASS}
              />
              {urlInvalid && (
                <p id="repository-url-error" className="mt-1 text-xs text-red-400">
                  {MISSING_REQUIREMENTS.REPO_URL}
                </p>
              )}
            </div>

            {mode === "edit" && urlChanged && (
              <p
                role="status"
                className="mt-4 rounded-onyx border border-amber-500/25 bg-amber-500/[0.06] px-3.5 py-3 text-sm leading-relaxed text-amber-200"
              >
                {URL_CHANGE_CREDENTIAL_WARNING}
              </p>
            )}

            {showSavedCredential && (
              <div className="mt-4 space-y-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
                <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Repository credential
                </p>
                {action === "keep" && (
                  <p role="status" className="text-sm text-gray-200">
                    Token saved. ONYX never shows a saved token; it is encrypted on the server.
                  </p>
                )}
                {action === "replace_token" && !state.token_verified && (
                  <p role="status" className="text-sm text-gray-200">
                    Enter a new token below, then check access before saving.
                  </p>
                )}
                {action === "replace_token" && state.token_verified && (
                  <p role="status" className="text-sm text-gray-200">
                    New token checked. It will replace the saved token when you save.
                  </p>
                )}
                {action === "remove_token" && (
                  <p role="status" className="text-sm text-amber-200">
                    The saved token will be removed when you save.
                  </p>
                )}
                {action === "use_connection" && (
                  <p role="status" className="text-sm text-gray-200">
                    This project will use your GitHub connection instead of the saved token when you
                    save.
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant={action === "keep" ? "secondary" : "ghost"}
                    size="sm"
                    aria-pressed={action === "keep"}
                    onClick={() => dispatch({ type: "SET_CREDENTIAL_ACTION", action: "keep" })}
                  >
                    Keep saved token
                  </Button>
                  <Button
                    type="button"
                    variant={action === "replace_token" ? "secondary" : "ghost"}
                    size="sm"
                    aria-pressed={action === "replace_token"}
                    onClick={() =>
                      dispatch({ type: "SET_CREDENTIAL_ACTION", action: "replace_token" })
                    }
                  >
                    Replace token
                  </Button>
                  <Button
                    type="button"
                    variant={action === "remove_token" ? "secondary" : "ghost"}
                    size="sm"
                    aria-pressed={action === "remove_token"}
                    onClick={() =>
                      dispatch({ type: "SET_CREDENTIAL_ACTION", action: "remove_token" })
                    }
                  >
                    Remove
                  </Button>
                </div>
              </div>
            )}

            {showConnectionCredential && (
              <div className="mt-4 space-y-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
                <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Repository credential
                </p>
                {action === "keep" && (
                  <p role="status" className="text-sm text-gray-200">
                    Using your GitHub connection. ONYX uses it only to read this repository.
                  </p>
                )}
                {action === "remove_token" && (
                  <p role="status" className="text-sm text-amber-200">
                    The GitHub connection credential will be removed from this project when you
                    save.
                  </p>
                )}
                {action === "use_connection" && (
                  <p role="status" className="text-sm text-gray-200">
                    This project will use your GitHub connection when you save.
                  </p>
                )}
                <div className="flex flex-wrap gap-2">
                  {action !== "keep" && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => dispatch({ type: "SET_CREDENTIAL_ACTION", action: "keep" })}
                    >
                      Keep connection
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant={action === "remove_token" ? "secondary" : "ghost"}
                    size="sm"
                    aria-pressed={action === "remove_token"}
                    onClick={() =>
                      dispatch({ type: "SET_CREDENTIAL_ACTION", action: "remove_token" })
                    }
                  >
                    Remove credential
                  </Button>
                </div>
              </div>
            )}

            {mode === "edit" &&
              action === "replace_token" &&
              state.token_verified &&
              !showSavedCredential && (
                <div className="mt-4 flex flex-wrap items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.05] p-3.5">
                  <p role="status" className="text-sm text-brass-200">
                    New token checked. It will be used when you save.
                  </p>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      dispatch({ type: "SET_CREDENTIAL_ACTION", action: "replace_token" })
                    }
                  >
                    Change token
                  </Button>
                </div>
              )}

            {mode === "edit" &&
              action === "use_connection" &&
              !showSavedCredential &&
              !showConnectionCredential && (
                <div className="mt-4 flex flex-wrap items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.05] p-3.5">
                  <p role="status" className="text-sm text-brass-200">
                    This project will use your GitHub connection when you save.
                  </p>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => dispatch({ type: "SET_CREDENTIAL_ACTION", action: "keep" })}
                  >
                    Cancel
                  </Button>
                </div>
              )}

            {mode === "edit" &&
              githubCanUseConnection &&
              action !== "use_connection" &&
              state.credential_source !== "github_connection" && (
                <div className="mt-4">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    leftIcon={<ArrowPathIcon className="h-4 w-4" />}
                    onClick={() =>
                      dispatch({ type: "SET_CREDENTIAL_ACTION", action: "use_connection" })
                    }
                  >
                    Use GitHub connection
                  </Button>
                </div>
              )}

            <div aria-live="polite" className="mt-4 space-y-3">
              {inspection.state.status === "checking" && (
                <p
                  role="status"
                  className="font-mono text-xs uppercase tracking-eyebrow text-brass-300"
                >
                  Checking repository access...
                </p>
              )}

              {inspection.state.status === "ready" && inspectionResult && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${
                        inspectionResult.visibility === "private"
                          ? "border-amber-500/25 bg-amber-500/[0.07] text-amber-300"
                          : "border-green-500/25 bg-green-500/[0.06] text-green-300"
                      }`}
                    >
                      {inspectionResult.visibility === "private"
                        ? "Private"
                        : inspectionResult.provider === "github"
                          ? "Public"
                          : "Publicly accessible"}
                    </span>
                    {inspectionResult.credential_used !== "none" && (
                      <span className="text-xs text-gray-400">
                        {getGitHubAccessLabel(inspectionResult)}
                      </span>
                    )}
                  </div>

                  {inspectionRepository && (
                    <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
                      <p className="text-sm font-medium text-white">
                        {inspectionRepository.full_name || inspectionRepository.name}
                      </p>
                      {inspectionRepository.description && (
                        <p className="mt-1 text-xs leading-relaxed text-gray-400">
                          {inspectionRepository.description}
                        </p>
                      )}
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-gray-500">
                        {inspectionRepository.language && (
                          <span className="font-mono">{inspectionRepository.language}</span>
                        )}
                        {Array.isArray(inspectionRepository.topics) &&
                          inspectionRepository.topics.map((topic) => (
                            <span
                              key={topic}
                              className="rounded-full border border-gray-800 px-2 py-0.5 font-mono text-[10px] text-gray-400"
                            >
                              {topic}
                            </span>
                          ))}
                      </div>
                    </div>
                  )}

                  <RepositoryBranchCombobox
                    id="project-branch"
                    branches={inspectionResult.branches || []}
                    value={state.repository.branch}
                    onChange={(branch) => dispatch({ type: "SET_BRANCH", value: branch })}
                    defaultBranch={inspectionResult.default_branch}
                    truncated={Boolean(inspectionResult.branches_truncated)}
                  />
                </div>
              )}

              {inspection.state.status === "credential_required" && (
                <p
                  role="alert"
                  className="rounded-onyx border border-amber-500/25 bg-amber-500/[0.06] px-3.5 py-3 text-sm leading-relaxed text-amber-200"
                >
                  {credentialRequiredMessage(inspection.state.reason)}
                </p>
              )}

              {inspection.state.status === "unreachable" && (
                <div className="space-y-2">
                  <p role="alert" className="text-sm leading-relaxed text-red-300">
                    {unreachableMessage(inspection.state)}
                  </p>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => inspection.retry()}
                  >
                    Retry
                  </Button>
                </div>
              )}
            </div>

            {showTokenField && (
              <div className="mt-4 space-y-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3.5">
                <label htmlFor="project-access-token" className={LABEL_CLASS}>
                  Project access token
                </label>
                <input
                  id="project-access-token"
                  type="password"
                  value={state.repository.access_token}
                  onChange={(event) => {
                    setTokenFieldError(null);
                    dispatch({ type: "SET_TOKEN", value: event.target.value });
                  }}
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={credentialError ? "true" : undefined}
                  aria-describedby={
                    credentialError
                      ? "project-access-token-error project-access-token-help"
                      : "project-access-token-help"
                  }
                  className={INPUT_CLASS}
                />
                <p id="project-access-token-help" className={HELP_CLASS}>
                  {isGithubRepo
                    ? GITHUB_TOKEN_HELP
                    : "Enter an access token that can read this repository. ONYX encrypts saved tokens."}
                </p>
                {credentialError && (
                  <p id="project-access-token-error" role="alert" className="text-xs text-red-300">
                    {credentialError}
                  </p>
                )}
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  isLoading={tokenCheckPending}
                  onClick={handleCheckToken}
                >
                  Check access
                </Button>
              </div>
            )}
          </section>
        )}

        <section className={SECTION_CLASS} aria-labelledby="details-heading">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">03</p>
          <h2 id="details-heading" className="mt-1 font-display text-2xl text-white">
            Project details
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-500">
            Name the project and choose how it is categorized and prioritized.
          </p>

          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label htmlFor="project-name" className={LABEL_CLASS}>
                Project name
              </label>
              <input
                id="project-name"
                type="text"
                value={state.name}
                onChange={(event) =>
                  dispatch({ type: "SET_FIELD", field: "name", value: event.target.value })
                }
                onBlur={() => setTouched((prev) => ({ ...prev, name: true }))}
                placeholder="Repository name"
                autoComplete="off"
                aria-invalid={nameInvalid ? "true" : undefined}
                aria-describedby={nameInvalid ? "project-name-error" : undefined}
                className={INPUT_CLASS}
              />
              {nameInvalid && (
                <p id="project-name-error" className="mt-1 text-xs text-red-400">
                  {MISSING_REQUIREMENTS.NAME}
                </p>
              )}
            </div>

            <div className="sm:col-span-2">
              <label htmlFor="project-description" className={LABEL_CLASS}>
                Description
              </label>
              <textarea
                id="project-description"
                rows={3}
                value={state.description}
                onChange={(event) =>
                  dispatch({ type: "SET_FIELD", field: "description", value: event.target.value })
                }
                placeholder="What does this repository do?"
                className={`${INPUT_CLASS} resize-y`}
              />
            </div>

            <div>
              <label htmlFor="project-category" className={LABEL_CLASS}>
                Category
              </label>
              <select
                ref={categorySelectRef}
                id="project-category"
                value={state.custom_category_active ? CUSTOM_CATEGORY_SELECT_VALUE : state.category}
                onChange={(event) =>
                  dispatch({
                    type: "SET_CATEGORY",
                    category: event.target.value,
                    custom_category: state.custom_category,
                  })
                }
                aria-invalid={state.category === "other" && showCustomError ? "true" : undefined}
                aria-describedby={
                  state.category === "other" && showCustomError
                    ? "custom-category-error"
                    : undefined
                }
                className={`${INPUT_CLASS} ${OPTION_CLASS}`}
              >
                <option value="" disabled>
                  Select a category
                </option>
                {BUILT_IN_CATEGORIES.map((category) => (
                  <option key={category.value} value={category.value}>
                    {category.label}
                  </option>
                ))}
                <option value={CUSTOM_CATEGORY_SELECT_VALUE}>Custom category...</option>
              </select>
              {mode === "create" && state.suggestion_reason && (
                <p
                  role="status"
                  className="mt-2 flex flex-wrap items-center gap-2 text-xs leading-relaxed text-brass-300"
                >
                  <span>{state.suggestion_reason}</span>
                  <button
                    type="button"
                    onClick={() => categorySelectRef.current?.focus()}
                    className="rounded text-xs font-medium text-white underline decoration-brass-400/50 underline-offset-2 hover:decoration-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    Change
                  </button>
                </p>
              )}
              {mode === "edit" && editSuggestion && (
                <div className="mt-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3">
                  <p className="text-xs leading-relaxed text-gray-400">
                    Suggested: <span className="text-gray-200">{editSuggestionLabel}</span>
                    {editSuggestion.reason ? ` — ${editSuggestion.reason}` : ""}
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      dispatch({ type: "APPLY_SUGGESTION", suggestion: editSuggestion })
                    }
                    className="mt-2 rounded text-xs font-medium text-brass-300 underline decoration-brass-400/50 underline-offset-2 hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    Use suggestion
                  </button>
                </div>
              )}
            </div>

            <div>
              <label htmlFor="project-priority" className={LABEL_CLASS}>
                Priority
              </label>
              <select
                id="project-priority"
                value={state.priority}
                onChange={(event) =>
                  dispatch({ type: "SET_FIELD", field: "priority", value: event.target.value })
                }
                className={`${INPUT_CLASS} ${OPTION_CLASS}`}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>

            {mode === "edit" && (
              <div>
                <label htmlFor="project-status" className={LABEL_CLASS}>
                  Status
                </label>
                <select
                  id="project-status"
                  value={state.status}
                  onChange={(event) =>
                    dispatch({ type: "SET_FIELD", field: "status", value: event.target.value })
                  }
                  className={`${INPUT_CLASS} ${OPTION_CLASS}`}
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                  <option value="archived">Archived</option>
                </select>
              </div>
            )}
          </div>

          {state.custom_category_active && (
            <div className="mt-4">
              <label htmlFor="custom-category" className={LABEL_CLASS}>
                Custom category
              </label>
              <input
                id="custom-category"
                type="text"
                value={state.custom_category}
                onChange={(event) =>
                  dispatch({ type: "SET_CUSTOM_CATEGORY", value: event.target.value })
                }
                onBlur={() => setCustomCategoryTouched(true)}
                maxLength={80}
                list="custom-category-suggestions"
                autoComplete="off"
                aria-invalid={showCustomError ? "true" : undefined}
                aria-describedby={showCustomError ? "custom-category-error" : undefined}
                className={INPUT_CLASS}
              />
              <datalist id="custom-category-suggestions">
                {customCategorySuggestions.map((value) => (
                  <option key={value} value={value} />
                ))}
              </datalist>
              <p className={HELP_CLASS}>
                Trimmed to 1-50 characters. ONYX collapses repeated whitespace.
              </p>
              {showCustomError && (
                <p id="custom-category-error" role="alert" className="mt-1 text-xs text-red-300">
                  {customValidation.error}
                </p>
              )}
            </div>
          )}

          <div className="mt-4">
            <label htmlFor="project-tag-input" className={LABEL_CLASS}>
              Tags
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                id="project-tag-input"
                type="text"
                value={tagInput}
                onChange={(event) => setTagInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    addTag();
                  }
                }}
                placeholder="Add a tag"
                autoComplete="off"
                className={`${INPUT_CLASS} max-w-[260px]`}
              />
              <Button type="button" variant="secondary" size="sm" onClick={addTag}>
                Add tag
              </Button>
            </div>
            {state.tags.length > 0 && (
              <ul className="mt-3 flex flex-wrap gap-2" aria-label="Project tags">
                {state.tags.map((tag) => (
                  <li
                    key={tag}
                    className="inline-flex items-center gap-1.5 rounded-full border border-gray-800 bg-[#0b0c0d] px-2.5 py-1 text-xs text-gray-300"
                  >
                    {tag}
                    <button
                      type="button"
                      aria-label={`Remove tag ${tag}`}
                      onClick={() => dispatch({ type: "REMOVE_TAG", tag })}
                      className="rounded-full text-gray-500 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    >
                      x
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className={SECTION_CLASS} aria-labelledby="scanning-heading">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-400">04</p>
          <h2 id="scanning-heading" className="mt-1 font-display text-2xl text-white">
            Scanning
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-gray-500">
            {scanMode === "live"
              ? "Live Application Scan runs Nuclei and OWASP ZAP against the authorized target below. No repository is required."
              : scanMode === "full_assessment"
                ? "Full Security Assessment combines repository scanners with authorized DAST testing (Nuclei, OWASP ZAP) and optional Lynis host audit."
                : "Repository Scan runs static analysis only. DAST and Lynis host-audit scanners are available in Live Application Scan or Full Security Assessment modes."}
          </p>

          <fieldset className="mt-5 space-y-5">
            <legend className="sr-only">Scan mode scanners</legend>
            {PROJECT_SCANNER_CATEGORIES.map((category) => {
              const scanners = visibleScanners.filter(
                (scanner) => scanner.category === category.key
              );
              if (scanners.length === 0) return null;
              return (
                <div key={category.key}>
                  <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                      {category.label}
                    </h3>
                    <span className="text-[11px] text-gray-600">{category.description}</span>
                  </div>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    {scanners.map((scanner) => {
                      const checked = state.scan_config.enabled_scanners.includes(scanner.value);
                      return (
                        <label
                          key={scanner.value}
                          htmlFor={`scanner-${scanner.value}`}
                          title={scanner.requirement || undefined}
                          className={`flex cursor-pointer items-start gap-2.5 rounded-onyx border p-3 transition-colors ${
                            checked
                              ? "border-brass-500/40 bg-brass-500/[0.05]"
                              : "border-gray-800 bg-[#0b0c0d] hover:border-gray-700"
                          }`}
                        >
                          <input
                            id={`scanner-${scanner.value}`}
                            type="checkbox"
                            checked={checked}
                            aria-label={scanner.label}
                            aria-describedby={
                              scanner.requirement
                                ? `scanner-${scanner.value}-requirement`
                                : undefined
                            }
                            onChange={() =>
                              dispatch({ type: "TOGGLE_SCANNER", scanner: scanner.value })
                            }
                            className="mt-0.5 h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] text-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                          />
                          <span className="min-w-0">
                            <span className="flex flex-wrap items-center gap-1.5">
                              <span className="text-sm font-medium text-white">
                                {scanner.label}
                              </span>
                              {scanner.requires === "dast" && checked && (
                                <span className="rounded border border-brass-500/25 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-brass-300">
                                  Target URL
                                </span>
                              )}
                              {scanner.requires === "host_audit" && checked && (
                                <span className="rounded border border-amber-500/25 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider text-amber-300">
                                  Host opt-in
                                </span>
                              )}
                            </span>
                            <span className="mt-0.5 block text-xs leading-relaxed text-gray-500">
                              {scanner.description}
                            </span>
                            {scanner.requirement && (
                              <span
                                id={`scanner-${scanner.value}-requirement`}
                                className="mt-1 block text-[11px] leading-relaxed text-gray-600"
                              >
                                {scanner.requirement}
                              </span>
                            )}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                  {category.key === "iac" && lynisSelected && (
                    <div className="mt-3 rounded-onyx border border-amber-500/25 bg-amber-500/[0.05] p-4">
                      <p className="font-mono text-[10px] uppercase tracking-eyebrow text-amber-300/80">
                        Host-level audit permission — required because Lynis is checked
                      </p>
                      <label htmlFor="lynis-host-audit" className="mt-2 flex items-start gap-2.5">
                        <input
                          id="lynis-host-audit"
                          type="checkbox"
                          checked={Boolean(state.scan_config.host_audit_enabled)}
                          aria-label="Allow Lynis host audit"
                          aria-invalid={hostAuditMissing ? "true" : undefined}
                          aria-describedby={
                            hostAuditMissing
                              ? "lynis-host-audit-help lynis-host-audit-error"
                              : "lynis-host-audit-help"
                          }
                          onChange={(event) =>
                            dispatch({
                              type: "SET_SCAN_FIELD",
                              field: "host_audit_enabled",
                              value: event.target.checked,
                            })
                          }
                          className="mt-0.5 h-4 w-4 rounded border-amber-500/40 bg-[#0b0c0d] text-amber-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                        />
                        <span>
                          <span className="block text-sm font-medium text-amber-100">
                            Allow Lynis to audit this ONYX server
                          </span>
                          <span
                            id="lynis-host-audit-help"
                            className="mt-0.5 block text-xs leading-relaxed text-amber-200/70"
                          >
                            Lynis checks the operating system of the ONYX server (Linux/macOS), not
                            your repository files. Leave this unchecked if you only want repository
                            scans, or uncheck Lynis above.
                          </span>
                        </span>
                      </label>
                      {hostAuditMissing && (
                        <p
                          id="lynis-host-audit-error"
                          role="alert"
                          className="mt-2 text-xs text-red-300"
                        >
                          {MISSING_REQUIREMENTS.HOST_AUDIT}
                        </p>
                      )}
                    </div>
                  )}
                  {category.key === "dast" && (dastSelected || requiresDast) && (
                    <div className="mt-3 rounded-onyx border border-brass-500/25 bg-brass-500/[0.04] p-4">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <label htmlFor="dast-target-url" className={LABEL_CLASS}>
                          Authorized target URL
                        </label>
                        <span className="font-mono text-[9px] uppercase tracking-wider text-brass-300">
                          Used by Nuclei + OWASP ZAP
                        </span>
                      </div>
                      <input
                        id="dast-target-url"
                        type="url"
                        value={state.scan_config.dast_target_url || ""}
                        onChange={(event) =>
                          dispatch({
                            type: "SET_SCAN_FIELD",
                            field: "dast_target_url",
                            value: event.target.value,
                          })
                        }
                        placeholder="https://staging.yourdomain.com"
                        autoComplete="off"
                        spellCheck={false}
                        aria-invalid={dastTargetMissing ? "true" : undefined}
                        aria-describedby={
                          dastTargetMissing
                            ? "dast-target-url-error dast-target-url-help"
                            : "dast-target-url-help"
                        }
                        className={INPUT_CLASS}
                      />
                      <div
                        id="dast-target-url-help"
                        className="mt-2 space-y-1 text-xs leading-relaxed text-gray-500"
                      >
                        <p>
                          Enter the deployed app&apos;s public address or public IP, for example{" "}
                          <span className="font-mono text-gray-300">
                            https://staging.yourdomain.com
                          </span>
                          .
                        </p>
                        <p>
                          Not your GitHub repository URL,{" "}
                          <span className="font-mono text-gray-400">localhost</span>, or a private
                          address like <span className="font-mono text-gray-400">192.168.x.x</span>.
                          ONYX scans from its server, so the site must be publicly reachable.
                        </p>
                        <p className="text-gray-600">
                          Only scan sites or public IPs you own or are explicitly authorized to
                          test. Loopback and private hosts are blocked unless the server allowlist
                          permits them.
                        </p>
                      </div>
                      {dastTargetMissing && (
                        <p
                          id="dast-target-url-error"
                          role="alert"
                          className="mt-2 text-xs text-red-300"
                        >
                          {MISSING_REQUIREMENTS.DAST_TARGET}
                        </p>
                      )}
                      <div className="mt-4 rounded-onyx border border-brass-500/20 bg-[#0b0c0d] p-3.5">
                        <label htmlFor="dast-authorized" className="flex items-start gap-2.5">
                          <input
                            id="dast-authorized"
                            type="checkbox"
                            checked={Boolean(state.scan_config.dast_authorized)}
                            aria-label="Confirm target ownership or authorization"
                            aria-invalid={dastAuthMissing ? "true" : undefined}
                            aria-describedby={
                              dastAuthMissing
                                ? "dast-authorized-help dast-authorized-error"
                                : "dast-authorized-help"
                            }
                            onChange={(event) =>
                              dispatch({
                                type: "SET_SCAN_FIELD",
                                field: "dast_authorized",
                                value: event.target.checked,
                              })
                            }
                            className="mt-0.5 h-4 w-4 rounded border-brass-500/40 bg-[#0b0c0d] text-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                          />
                          <span>
                            <span className="block text-sm font-medium text-white">
                              I own this target or have explicit permission to test it
                            </span>
                            <span
                              id="dast-authorized-help"
                              className="mt-0.5 block text-xs leading-relaxed text-gray-500"
                            >
                              Required before Nuclei or OWASP ZAP can send requests. Changing the
                              target URL clears this confirmation.
                            </span>
                          </span>
                        </label>
                        {dastAuthMissing && (
                          <p
                            id="dast-authorized-error"
                            role="alert"
                            className="mt-2 text-xs text-red-300"
                          >
                            {MISSING_REQUIREMENTS.DAST_AUTHORIZATION}
                          </p>
                        )}
                      </div>
                      {!requiresDast && (
                        <p className="mt-2 text-xs text-gray-500">
                          Not testing a live website? Uncheck Nuclei and OWASP ZAP above to skip
                          this step.
                        </p>
                      )}
                    </div>
                  )}
                  {category.key === "dast" && requiresDast && dastScannerMissing && (
                    <p role="alert" className="mt-2 text-xs text-red-300">
                      {MISSING_REQUIREMENTS.DAST_SCANNER}
                    </p>
                  )}
                </div>
              );
            })}
          </fieldset>

          <div className="mt-5 border-t border-gray-800/80 pt-4">
            <button
              type="button"
              onClick={() => setShowAdvanced((value) => !value)}
              aria-expanded={showAdvanced}
              aria-controls="scanning-advanced"
              className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1.5 text-xs font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Advanced
              <span aria-hidden="true">{showAdvanced ? "-" : "+"}</span>
            </button>

            {showAdvanced && (
              <div id="scanning-advanced" className="mt-4 space-y-4">
                {requiresRepository && (
                  <label htmlFor="auto-scan-on-push" className="flex items-start gap-2.5">
                    <input
                      id="auto-scan-on-push"
                      type="checkbox"
                      checked={state.scan_config.auto_scan_on_push}
                      aria-label="Auto-scan on push"
                      onChange={(event) =>
                        dispatch({
                          type: "SET_SCAN_FIELD",
                          field: "auto_scan_on_push",
                          value: event.target.checked,
                        })
                      }
                      className="mt-0.5 h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] text-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    />
                    <span>
                      <span className="block text-sm text-white">Auto-scan on push</span>
                      <span className="mt-0.5 block text-xs leading-relaxed text-gray-500">
                        Starts a post-push cloud scan when ONYX receives a repository push webhook.
                        It is not a pre-push gate; use onyx hooks install locally for pre-push
                        checks.
                      </span>
                    </span>
                  </label>
                )}

                <div>
                  <label htmlFor="scan-timeout-minutes" className={LABEL_CLASS}>
                    Scan timeout (minutes)
                  </label>
                  <input
                    id="scan-timeout-minutes"
                    type="number"
                    min={5}
                    max={180}
                    value={state.scan_config.scan_timeout_minutes}
                    onChange={(event) =>
                      dispatch({
                        type: "SET_SCAN_FIELD",
                        field: "scan_timeout_minutes",
                        value: event.target.value === "" ? "" : Number(event.target.value),
                      })
                    }
                    aria-invalid={timeoutMissing ? "true" : undefined}
                    aria-describedby={
                      timeoutMissing ? "scan-timeout-error scan-timeout-help" : "scan-timeout-help"
                    }
                    className={`${INPUT_CLASS} max-w-[180px]`}
                  />
                  <p id="scan-timeout-help" className={HELP_CLASS}>
                    Allowed range: 5-180 minutes. Default is 60 minutes.
                  </p>
                  {timeoutMissing && (
                    <p id="scan-timeout-error" className="mt-1 text-xs text-red-400">
                      {MISSING_REQUIREMENTS.TIMEOUT}
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        </section>
      </div>

      {embedded && (
        <div className="sticky bottom-4 z-20 rounded-panel border border-gray-800/80 bg-[#0e1011]/95 p-4 shadow-panel backdrop-blur">
          <div id="setup-missing-requirements" role="status" aria-live="polite">
            {missing.length > 0 && (
              <p className="mb-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-xs leading-relaxed text-gray-300">
                {missing.length} required item{missing.length === 1 ? "" : "s"} remaining:{" "}
                {missing.join(" ")}
              </p>
            )}
          </div>
          {formError && (
            <p
              role="alert"
              className="mb-3 rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-3 py-2 text-xs leading-relaxed text-red-300"
            >
              {formError}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-gray-500">
              Changes apply to future scans, schedules, and webhook events.
            </p>
            <Button
              type="submit"
              variant="primary"
              disabled={missing.length > 0}
              isLoading={mutation.isPending}
              aria-describedby={missing.length > 0 ? "setup-missing-requirements" : undefined}
            >
              {mode === "edit" ? "Save changes" : "Create project"}
            </Button>
          </div>
        </div>
      )}

      {!embedded && (
        <aside
          aria-label="Setup Summary"
          className="space-y-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 xl:sticky xl:top-6"
        >
          <h2 className="font-display text-xl text-white">Setup Summary</h2>
          <dl className="space-y-2 text-sm">
            <div className="flex items-start justify-between gap-3">
              <dt className="text-gray-500">Mode</dt>
              <dd className="text-right text-gray-200">
                {PROJECT_SCAN_MODES.find((option) => option.value === scanMode)?.label ||
                  "Repository Scan"}
              </dd>
            </div>
            {requiresRepository ? (
              <>
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-gray-500">Repository</dt>
                  <dd className="min-w-0 text-right text-gray-200">
                    {getSummaryRepositoryName(inspection.state)}
                  </dd>
                </div>
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-gray-500">Access</dt>
                  <dd className="text-gray-200">
                    {getSummaryAccessLabel({
                      url: state.repository.url,
                      inspectionState: inspection.state,
                    })}
                  </dd>
                </div>
                <div className="flex items-start justify-between gap-3">
                  <dt className="text-gray-500">Branch</dt>
                  <dd className="break-all text-right text-gray-200">
                    {state.repository.branch || "Not selected"}
                  </dd>
                </div>
              </>
            ) : (
              <div className="flex items-start justify-between gap-3">
                <dt className="text-gray-500">Repository</dt>
                <dd className="text-right text-gray-200">Not required</dd>
              </div>
            )}
            {requiresDast && (
              <div className="flex items-start justify-between gap-3">
                <dt className="text-gray-500">Target</dt>
                <dd className="break-all text-right text-xs text-gray-200">
                  {state.scan_config.dast_target_url?.trim() || "Not set"}
                </dd>
              </div>
            )}
            <div className="flex items-start justify-between gap-3">
              <dt className="text-gray-500">Category</dt>
              <dd className="text-right text-gray-200">{getSummaryCategoryLabel(state)}</dd>
            </div>
            <div className="flex items-start justify-between gap-3">
              <dt className="text-gray-500">Scanners</dt>
              <dd className="text-gray-200">
                {state.scan_config.enabled_scanners.length} of {PROJECT_AVAILABLE_SCANNERS.length}{" "}
                enabled
              </dd>
            </div>
          </dl>

          <div id="setup-missing-requirements" role="status" aria-live="polite">
            {missing.length > 0 && (
              <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3">
                <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Missing requirements
                </p>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-gray-300">
                  {missing.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {formError && (
            <p
              role="alert"
              className="rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-3 py-2 text-xs leading-relaxed text-red-300"
            >
              {formError}
            </p>
          )}

          <Button
            type="submit"
            variant="primary"
            className="w-full"
            disabled={missing.length > 0}
            isLoading={mutation.isPending}
            aria-describedby={missing.length > 0 ? "setup-missing-requirements" : undefined}
          >
            {mode === "edit" ? "Save changes" : "Create project"}
          </Button>
        </aside>
      )}
    </form>
  );
};

export default ProjectSetupForm;
