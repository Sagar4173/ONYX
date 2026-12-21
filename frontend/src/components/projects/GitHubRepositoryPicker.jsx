import { useMemo, useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import {
  ArrowPathIcon,
  CheckIcon,
  ChevronUpDownIcon,
  ExclamationTriangleIcon,
  UserCircleIcon,
} from "@heroicons/react/24/outline";
import { Button } from "../ui/StyleComponents";
import { getApiErrorMessage, githubIntegrationAPI } from "../../services/api";
import { GITHUB_SCOPE_DISCLOSURE } from "../../utils/githubIntegration";
import { repositoryUrlFromGitHubItem } from "./projectSetupHelpers";

const STATUS_CLASS =
  "rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3.5 py-3 text-sm leading-relaxed text-gray-400";

const repositoryKey = (item) => item?.id || item?.full_name;

const GitHubRepositoryPicker = ({
  integration,
  onSelect,
  returnTo = "/projects/new",
  selectedUrl,
}) => {
  const state = integration?.state || "loading";
  const connection = integration?.connection || null;
  const connectMutation = integration?.connectMutation;
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [selectedKey, setSelectedKey] = useState(null);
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

  const selectedRepository = useMemo(() => {
    if (selectedUrl !== undefined) {
      const url = typeof selectedUrl === "string" ? selectedUrl.trim() : "";
      if (!url) return null;
      return repositories.find((item) => repositoryUrlFromGitHubItem(item) === url) || null;
    }
    if (!selectedKey) return null;
    return repositories.find((item) => repositoryKey(item) === selectedKey) || null;
  }, [repositories, selectedKey, selectedUrl]);

  const listboxId = "github-repo-listbox";
  const activeId = open && filtered[activeIndex] ? `github-repo-option-${activeIndex}` : undefined;

  const openList = () => {
    setOpen(true);
    setSearch("");
    const selectedIndex = selectedRepository
      ? repositories.findIndex((item) => repositoryKey(item) === repositoryKey(selectedRepository))
      : -1;
    setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
  };

  const selectRepository = (repo) => {
    if (!repo) return;
    setSelectedKey(repositoryKey(repo));
    onSelect?.(repo);
    setOpen(false);
    setSearch("");
    setActiveIndex(0);
  };

  const handleKeyDown = (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) {
        openList();
        return;
      }
      setActiveIndex((index) => Math.min(index + 1, Math.max(filtered.length - 1, 0)));
    } else if (event.key === "ArrowUp") {
      if (!open) return;
      event.preventDefault();
      setActiveIndex((index) => Math.max(index - 1, 0));
    } else if (event.key === "Enter") {
      if (open && filtered[activeIndex]) {
        event.preventDefault();
        selectRepository(filtered[activeIndex]);
      }
    } else if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        setOpen(false);
        setSearch("");
      }
    }
  };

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
        <div
          className="relative"
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) {
              setOpen(false);
              setSearch("");
            }
          }}
        >
          <input
            id="github-repo-search"
            type="text"
            role="combobox"
            aria-expanded={open}
            aria-controls={listboxId}
            aria-activedescendant={activeId}
            aria-autocomplete="list"
            value={open ? search : selectedRepository?.full_name || ""}
            onFocus={openList}
            onClick={() => {
              if (!open) openList();
            }}
            onChange={(event) => {
              setOpen(true);
              setSearch(event.target.value);
              setActiveIndex(0);
            }}
            onKeyDown={handleKeyDown}
            placeholder="Search loaded repositories"
            autoComplete="off"
            className="w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] py-2 pr-9 pl-3.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30"
          />
          <ChevronUpDownIcon className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-gray-600" />
          {open && !listError && (
            <div className="absolute z-20 mt-1 w-full overflow-hidden rounded-onyx border border-gray-800 bg-[#0e1011] shadow-xl">
              {repositoriesQuery.isLoading ? (
                <p role="status" className="px-3 py-2.5 text-sm text-gray-500">
                  Loading repositories...
                </p>
              ) : repositories.length === 0 ? (
                <p role="status" className="px-3 py-2.5 text-sm text-gray-500">
                  No repositories found for this GitHub account.
                </p>
              ) : filtered.length === 0 ? (
                <p role="status" className="px-3 py-2.5 text-sm text-gray-500">
                  No loaded repositories match your search.
                </p>
              ) : (
                <ul
                  id={listboxId}
                  role="listbox"
                  aria-label="GitHub repositories"
                  className="max-h-72 overflow-y-auto py-1"
                >
                  {filtered.map((repo, index) => {
                    const isSelected =
                      selectedRepository !== null &&
                      repositoryKey(selectedRepository) === repositoryKey(repo);
                    return (
                      <li
                        key={repo.id || repo.full_name}
                        id={`github-repo-option-${index}`}
                        role="option"
                        aria-selected={isSelected}
                        onMouseDown={(event) => event.preventDefault()}
                        onMouseEnter={() => setActiveIndex(index)}
                        onClick={() => selectRepository(repo)}
                        className={`cursor-pointer px-3 py-2.5 text-left text-sm ${
                          index === activeIndex
                            ? "bg-brass-500/10 text-brass-200"
                            : "text-gray-300 hover:bg-white/[0.04]"
                        }`}
                      >
                        <span className="flex flex-wrap items-center gap-2">
                          {isSelected && <CheckIcon className="h-3.5 w-3.5 text-brass-300" />}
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
                            <span className="font-mono text-[10px] text-gray-500">
                              {repo.language}
                            </span>
                          )}
                        </span>
                        {repo.description && (
                          <span className="mt-1 block text-xs leading-relaxed text-gray-500">
                            {repo.description}
                          </span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}

              {repositoriesQuery.hasNextPage && (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-800/80 bg-[#0b0c0d] px-3 py-2">
                  <p className="text-xs text-gray-500">
                    More repositories may be available. Load more to see them.
                  </p>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-busy={repositoriesQuery.isFetchingNextPage}
                    onClick={() => {
                      if (!repositoriesQuery.isFetchingNextPage) repositoriesQuery.fetchNextPage();
                    }}
                  >
                    {repositoriesQuery.isFetchingNextPage ? "Loading..." : "Load more"}
                  </Button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {listError && (
        <div role="alert" className="rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-3.5">
          <p className="text-sm text-red-300">{listError}</p>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="mt-2"
            onClick={() => repositoriesQuery.refetch()}
            isLoading={repositoriesQuery.isFetching}
          >
            Try again
          </Button>
        </div>
      )}
    </div>
  );
};

export default GitHubRepositoryPicker;
