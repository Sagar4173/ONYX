import { useEffect, useId, useRef, useState } from "react";
import { getApiErrorMessage, projectsAPI } from "../../services/api";

const DEFAULT_INPUT_CLASSES =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 transition-colors";

const DEFAULT_LABEL_CLASSES =
  "mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";

/**
 * Repository branch selector that detects the remote default branch and
 * offers all remote branches as a dropdown. Falls back to a manual input when
 * the repository has not been entered yet or branch lookup fails.
 */
const RepositoryBranchField = ({
  url,
  branch,
  onBranchChange,
  accessToken = "",
  projectId,
  debounceMs = 400,
  label = "Branch",
  className = DEFAULT_INPUT_CLASSES,
  labelClassName = DEFAULT_LABEL_CLASSES,
}) => {
  const fieldId = useId();
  const branchRef = useRef(branch);
  const onBranchChangeRef = useRef(onBranchChange);
  branchRef.current = branch;
  onBranchChangeRef.current = onBranchChange;

  const [branches, setBranches] = useState([]);
  const [defaultBranch, setDefaultBranch] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [retryKey, setRetryKey] = useState(0);

  const trimmedUrl = (url || "").trim();
  const trimmedToken = (accessToken || "").trim();

  useEffect(() => {
    if (!trimmedUrl) {
      setBranches([]);
      setDefaultBranch(null);
      setIsLoading(false);
      setError(null);
      return undefined;
    }

    let cancelled = false;
    const payload = { repository_url: trimmedUrl };
    if (trimmedToken) {
      payload.access_token = trimmedToken;
    }
    if (projectId) {
      payload.project_id = projectId;
    }

    setIsLoading(true);
    setError(null);

    const timer = setTimeout(async () => {
      try {
        const data = await projectsAPI.getRepositoryBranches(payload);
        if (cancelled) return;

        const rawBranches = Array.isArray(data?.branches) ? data.branches : [];
        const detectedDefault =
          data?.default_branch || (rawBranches.length > 0 ? rawBranches[0] : null);
        const options = [];
        const seen = new Set();
        for (const name of [detectedDefault, ...rawBranches]) {
          if (typeof name === "string" && name && !seen.has(name)) {
            seen.add(name);
            options.push(name);
          }
        }

        setDefaultBranch(detectedDefault);
        setBranches(options);
        setIsLoading(false);

        const currentBranch = branchRef.current;
        if (
          options.length > 0 &&
          detectedDefault &&
          (!currentBranch || !options.includes(currentBranch))
        ) {
          onBranchChangeRef.current?.(detectedDefault);
        }
      } catch (lookupError) {
        if (cancelled) return;
        setBranches([]);
        setDefaultBranch(null);
        setIsLoading(false);
        setError(getApiErrorMessage(lookupError, "Could not load branches for this repository."));
      }
    }, debounceMs);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [trimmedUrl, trimmedToken, projectId, retryKey, debounceMs]);

  const hasBranchOptions = branches.length > 0;

  return (
    <div>
      <label htmlFor={fieldId} className={labelClassName}>
        {label}
      </label>
      {hasBranchOptions ? (
        <select
          id={fieldId}
          value={branch || ""}
          onChange={(event) => onBranchChange?.(event.target.value)}
          className={`${className} cursor-pointer [&>option]:bg-[#0e1011]`}
        >
          {branches.map((name) => (
            <option key={name} value={name}>
              {name === defaultBranch ? `${name} (default)` : name}
            </option>
          ))}
        </select>
      ) : (
        <input
          id={fieldId}
          type="text"
          value={branch || ""}
          onChange={(event) => onBranchChange?.(event.target.value)}
          placeholder="main"
          aria-busy={isLoading || undefined}
          className={className}
        />
      )}
      {isLoading && (
        <p className="mt-2 font-mono text-[10px] text-gray-600">Detecting branches...</p>
      )}
      {!isLoading && hasBranchOptions && defaultBranch && (
        <p className="mt-2 font-mono text-[10px] text-gray-600">
          Default branch detected: {defaultBranch}
        </p>
      )}
      {error && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-red-300">
          <span role="alert">{error}</span>
          <button
            type="button"
            onClick={() => setRetryKey((value) => value + 1)}
            className="rounded-onyx border border-gray-700 px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-gray-300 transition-colors hover:border-brass-400/50 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
          >
            Retry
          </button>
        </div>
      )}
    </div>
  );
};

export default RepositoryBranchField;
