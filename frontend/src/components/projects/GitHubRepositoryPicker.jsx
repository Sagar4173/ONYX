import { useMemo, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import {
  ArrowPathIcon,
  ExclamationTriangleIcon,
  UserCircleIcon,
} from "@heroicons/react/24/outline";
import { Button } from "../ui/StyleComponents";
import { getApiErrorMessage, githubIntegrationAPI } from "../../services/api";
import { GITHUB_SCOPE_DISCLOSURE } from "../../utils/githubIntegration";

const STATUS_CLASS =
  "rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-3 text-sm leading-relaxed text-gray-400";

const GitHubRepositoryPicker = ({ integration, onSelect, returnTo = "/projects/new" }) => {
  const state = integration?.state || "loading";
  const connection = integration?.connection || null;
  const connectMutation = integration?.connectMutation;
  const [search, setSearch] = useState("");
  const isConnected = state === "connected";

  const repositoriesQuery = useInfiniteQuery({
    queryKey: ["githubRepositories"],
    queryFn: ({ pageParam }) => githubIntegrationAPI.getRepositories(pageParam),
    initialPageParam: 1,
    getNextPageParam: (lastPage) => (lastPage?.has_more ? (lastPage.page || 1) + 1 : undefined),
    enabled: isConnected,
    retry: false,
  });

  const repositories = useMemo(() => {
    const raw = repositoriesQuery.data?.pages?.flatMap((page) => page?.items || []) || [];
    const seen = new Set();
    return raw.filter((item) => {
      const key = item?.id || item?.full_name;
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [repositoriesQuery.data]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return repositories;
    return repositories.filter((item) =>
      [item.full_name, item.description, item.language]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(term))
    );
  }, [repositories, search]);

  const startConnect = () => {
    connectMutation?.mutate?.(returnTo);
  };

  const connectError =
    connectMutation?.isError && connectMutation?.error
      ? getApiErrorMessage(connectMutation.error, "Could not start GitHub connection.")
      : null;

  if (state === "unconfigured") {
    return (
      <p className={STATUS_CLASS}>
        GitHub connection is not configured on this server. Enter a repository URL below.
      </p>
    );
  }

  if (state === "loading") {
    return (
      <p role="status" className={STATUS_CLASS}>
        Checking GitHub connection...
      </p>
    );
  }

  if (state === "disconnected") {
    return (
      <div className="space-y-3">
        <p className={STATUS_CLASS}>{GITHUB_SCOPE_DISCLOSURE}</p>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={startConnect}
          isLoading={Boolean(connectMutation?.isPending)}
          leftIcon={<ArrowPathIcon className="h-4 w-4" />}
        >
          Connect GitHub
        </Button>
        {connectError && (
          <p role="alert" className="text-sm text-red-300">
            {connectError}
          </p>
        )}
      </div>
    );
  }

  if (state === "needs_reauthorization") {
    return (
      <div className="space-y-3">
        <div className={STATUS_CLASS}>
          <div className="flex items-center gap-2">
            {connection?.avatar_url ? (
              <img
                src={connection.avatar_url}
                alt=""
                className="h-7 w-7 rounded-full border border-gray-800"
              />
            ) : (
              <UserCircleIcon className="h-7 w-7 text-gray-600" />
            )}
            <span className="text-sm text-white">{connection?.login || "GitHub account"}</span>
          </div>
          <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-amber-300">
            <ExclamationTriangleIcon className="h-4 w-4" />
            Reconnect GitHub required
          </p>
          <p className="mt-1 text-xs text-gray-500">
            Repository browsing is disabled until GitHub is reconnected. You can still enter a
            public repository URL or supply an access token after checking the URL.
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={startConnect}
          isLoading={Boolean(connectMutation?.isPending)}
          leftIcon={<ArrowPathIcon className="h-4 w-4" />}
        >
          Reconnect GitHub
        </Button>
        {connectError && (
          <p role="alert" className="text-sm text-red-300">
            {connectError}
          </p>
        )}
      </div>
    );
  }

  const listError = repositoriesQuery.isError
    ? getApiErrorMessage(repositoriesQuery.error, "Could not load GitHub repositories.")
    : null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          {connection?.avatar_url ? (
            <img
              src={connection.avatar_url}
              alt=""
              className="h-8 w-8 rounded-full border border-gray-800"
            />
          ) : (
            <UserCircleIcon className="h-8 w-8 text-gray-600" />
          )}
          <div className="min-w-0">
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Connected GitHub account
            </p>
            <p className="truncate text-sm text-white">{connection?.login || "GitHub account"}</p>
          </div>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={startConnect}
          isLoading={Boolean(connectMutation?.isPending)}
        >
          Reconnect GitHub
        </Button>
      </div>

      {connectError && (
        <p role="alert" className="text-sm text-red-300">
          {connectError}
        </p>
      )}

      <div>
        <label
          htmlFor="github-repo-search"
          className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500"
        >
          Search loaded repositories
        </label>
        <input
          id="github-repo-search"
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Filter by name, description, or language"
          autoComplete="off"
          className="w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30"
        />
      </div>

      {repositoriesQuery.isLoading ? (
        <p role="status" className="text-sm text-gray-500">
          Loading repositories...
        </p>
      ) : listError ? (
        <div role="alert" className="rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-3.5">
          <p className="text-sm text-red-300">{listError}</p>
        </div>
      ) : repositories.length === 0 ? (
        <p role="status" className={STATUS_CLASS}>
          No repositories found for this GitHub account.
        </p>
      ) : filtered.length === 0 ? (
        <p role="status" className={STATUS_CLASS}>
          No loaded repositories match your search.
        </p>
      ) : (
        <ul aria-label="GitHub repositories" className="space-y-2">
          {filtered.map((repo) => (
            <li key={repo.id || repo.full_name}>
              <button
                type="button"
                onClick={() => onSelect?.(repo)}
                className="w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3 text-left transition-colors hover:border-brass-500/30 hover:bg-brass-500/[0.04] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
              >
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-white">{repo.full_name}</span>
                  <span
                    className={`rounded-full border px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow ${
                      repo.private
                        ? "border-amber-500/25 bg-amber-500/[0.07] text-amber-300"
                        : "border-green-500/25 bg-green-500/[0.06] text-green-300"
                    }`}
                  >
                    {repo.private ? "Private" : "Public"}
                  </span>
                  {repo.archived && (
                    <span className="rounded-full border border-gray-700 bg-gray-800/60 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-gray-400">
                      Archived
                    </span>
                  )}
                  {repo.language && (
                    <span className="font-mono text-[10px] text-gray-500">{repo.language}</span>
                  )}
                </span>
                {repo.description && (
                  <span className="mt-1 block text-xs leading-relaxed text-gray-500">
                    {repo.description}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}

      {repositoriesQuery.hasNextPage && !listError && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-2.5">
          <p className="text-xs text-gray-500">
            More repositories may be available. Load more to see them.
          </p>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => repositoriesQuery.fetchNextPage()}
            isLoading={repositoriesQuery.isFetchingNextPage}
          >
            Load more
          </Button>
        </div>
      )}
    </div>
  );
};

export default GitHubRepositoryPicker;
