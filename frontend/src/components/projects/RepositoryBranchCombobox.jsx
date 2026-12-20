import { useMemo, useState } from "react";
import { CheckIcon } from "@heroicons/react/24/outline";

export const EMPTY_REPOSITORY_MESSAGE =
  "This repository has no branches yet. Push a commit before creating a project.";
export const TRUNCATED_BRANCHES_MESSAGE =
  "Branch list is truncated. Enter a branch name manually if it is not listed.";

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 disabled:cursor-not-allowed disabled:opacity-60";

function orderBranches(branches, defaultBranch) {
  const source = Array.isArray(branches) ? branches : [];
  const seen = new Set();
  const ordered = [];
  if (defaultBranch && source.includes(defaultBranch)) {
    ordered.push(defaultBranch);
    seen.add(defaultBranch);
  }
  for (const branch of source) {
    if (typeof branch !== "string" || !branch || seen.has(branch)) continue;
    seen.add(branch);
    ordered.push(branch);
  }
  return ordered;
}

const RepositoryBranchCombobox = ({
  id = "repository-branch",
  branches = [],
  value = "",
  onChange,
  defaultBranch = null,
  truncated = false,
  disabled = false,
  label = "Branch",
  labelClassName = "mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500",
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const ordered = useMemo(() => orderBranches(branches, defaultBranch), [branches, defaultBranch]);
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return ordered;
    return ordered.filter((branch) => branch.toLowerCase().includes(term));
  }, [ordered, query]);
  const [manualBranch, setManualBranch] = useState("");

  if (!truncated && ordered.length === 0) {
    return (
      <div>
        <span className={labelClassName}>{label}</span>
        <p
          role="status"
          className="rounded-onyx border border-brass-500/25 bg-brass-500/[0.06] px-3.5 py-3 text-sm text-brass-200"
        >
          {EMPTY_REPOSITORY_MESSAGE}
        </p>
      </div>
    );
  }

  const selectBranch = (branch) => {
    onChange?.(branch);
    setOpen(false);
    setQuery("");
    setActiveIndex(0);
  };

  const handleKeyDown = (event) => {
    if (disabled) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setQuery("");
        setActiveIndex(0);
      } else {
        setActiveIndex((index) => Math.min(index + 1, Math.max(filtered.length - 1, 0)));
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) => Math.max(index - 1, 0));
    } else if (event.key === "Enter") {
      if (open && filtered[activeIndex]) {
        event.preventDefault();
        selectBranch(filtered[activeIndex]);
      }
    } else if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        setOpen(false);
        setQuery("");
      }
    }
  };

  const listboxId = `${id}-listbox`;
  const activeId = open && filtered[activeIndex] ? `${id}-option-${activeIndex}` : undefined;

  return (
    <div className="space-y-2">
      <label htmlFor={id} className={labelClassName}>
        {label}
      </label>
      <div
        className="relative"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) {
            setOpen(false);
            setQuery("");
          }
        }}
      >
        <input
          id={id}
          type="text"
          role="combobox"
          aria-label={label}
          aria-expanded={open}
          aria-controls={listboxId}
          aria-activedescendant={activeId}
          aria-autocomplete="list"
          autoComplete="off"
          disabled={disabled}
          value={open ? query : value || ""}
          onFocus={() => {
            if (disabled) return;
            setOpen(true);
            setQuery("");
            const selectedIndex = ordered.indexOf(value);
            setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0);
          }}
          onChange={(event) => {
            setOpen(true);
            setQuery(event.target.value);
            setActiveIndex(0);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search branches"
          className={INPUT_CLASS}
        />
        {open && !disabled && (
          <ul
            id={listboxId}
            role="listbox"
            aria-label={`${label} options`}
            className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-onyx border border-gray-800 bg-[#0e1011] py-1 shadow-xl"
          >
            {filtered.length === 0 ? (
              <li className="px-3 py-2 text-sm text-gray-500">No branches match your search.</li>
            ) : (
              filtered.map((branch, index) => (
                <li
                  key={branch}
                  id={`${id}-option-${index}`}
                  role="option"
                  aria-selected={branch === value}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => selectBranch(branch)}
                  className={`flex cursor-pointer items-center justify-between gap-2 px-3 py-2 text-sm ${
                    index === activeIndex
                      ? "bg-brass-500/10 text-brass-200"
                      : "text-gray-300 hover:bg-white/[0.04]"
                  }`}
                >
                  <span className="flex items-center gap-2">
                    {branch === value && <CheckIcon className="h-3.5 w-3.5 text-brass-300" />}
                    <span>{branch}</span>
                    {branch === defaultBranch && (
                      <span className="rounded-full border border-brass-500/25 bg-brass-500/[0.07] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-300">
                        default
                      </span>
                    )}
                  </span>
                </li>
              ))
            )}
          </ul>
        )}
      </div>

      {truncated && (
        <div className="space-y-2 rounded-onyx border border-brass-500/20 bg-brass-500/[0.04] p-3">
          <p className="text-xs leading-relaxed text-brass-200">{TRUNCATED_BRANCHES_MESSAGE}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <label htmlFor={`${id}-manual`} className="sr-only">
              Enter branch manually
            </label>
            <input
              id={`${id}-manual`}
              type="text"
              value={manualBranch}
              onChange={(event) => setManualBranch(event.target.value)}
              placeholder="Enter branch manually"
              autoComplete="off"
              className={INPUT_CLASS}
            />
            <button
              type="button"
              disabled={!manualBranch.trim()}
              onClick={() => {
                const next = manualBranch.trim();
                if (!next) return;
                selectBranch(next);
                setManualBranch("");
              }}
              className="whitespace-nowrap rounded-onyx border border-brass-500/30 bg-brass-500/[0.08] px-3.5 py-2 text-sm text-brass-200 transition-colors hover:bg-brass-500/[0.14] disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Use branch
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default RepositoryBranchCombobox;
