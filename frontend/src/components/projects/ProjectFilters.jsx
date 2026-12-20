import { motion } from "framer-motion";
import { useState, useEffect } from "react";
import { MagnifyingGlassIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { getCategoryLabel } from "../../utils/projectCategory";

const statusOptions = [
  { value: "", label: "All Statuses" },
  { value: "active", label: "Active" },
  { value: "inactive", label: "Inactive" },
  { value: "archived", label: "Archived" },
];

const sortOptions = [
  { value: "name", label: "Name" },
  { value: "created_at", label: "Created" },
  { value: "last_scan", label: "Last Scan" },
  { value: "security_score", label: "Security Score" },
];

const selectClasses =
  "h-10 cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 text-sm text-gray-300 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011] [&>option]:text-gray-200";

const ProjectFilters = ({
  filters,
  onFilterChange,
  sort,
  onSortChange,
  viewMode,
  onViewModeChange,
  categories,
  priorities,
  total,
}) => {
  const [searchInput, setSearchInput] = useState(filters.search || "");

  useEffect(() => {
    const timer = setTimeout(() => {
      if (searchInput !== (filters.search || "")) {
        onFilterChange({ ...filters, search: searchInput });
      }
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchInput]);

  useEffect(() => {
    setSearchInput(filters.search || "");
  }, [filters.search]);

  const activeFilters = [];
  if (filters.status) activeFilters.push({ key: "status", label: `Status: ${filters.status}` });
  if (filters.category)
    activeFilters.push({
      key: "category",
      label: `Category: ${getCategoryLabel({ category: filters.category })}`,
    });
  if (filters.priority)
    activeFilters.push({ key: "priority", label: `Priority: ${filters.priority}` });

  const removeFilter = (key) => {
    onFilterChange({ ...filters, [key]: "" });
  };

  const clearAll = () => {
    onFilterChange({ search: "", status: "", category: "", priority: "" });
    setSearchInput("");
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4"
    >
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative w-full min-w-[200px] sm:flex-1">
          <MagnifyingGlassIcon className="absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-600" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search projects..."
            className="h-10 w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] pl-10 pr-4 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30"
          />
        </div>

        <select
          value={filters.status}
          onChange={(e) => onFilterChange({ ...filters, status: e.target.value })}
          aria-label="Filter by status"
          className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
        >
          {statusOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>

        {categories?.length > 0 && (
          <select
            value={filters.category}
            onChange={(e) => onFilterChange({ ...filters, category: e.target.value })}
            aria-label="Filter by category"
            className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        )}

        {priorities?.length > 0 && (
          <select
            value={filters.priority}
            onChange={(e) => onFilterChange({ ...filters, priority: e.target.value })}
            aria-label="Filter by priority"
            className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
          >
            <option value="">All Priorities</option>
            {priorities.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </select>
        )}

        <select
          value={sort?.field || "name"}
          onChange={(e) => onSortChange?.({ ...sort, field: e.target.value })}
          aria-label="Sort projects"
          className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
        >
          {sortOptions.map((o) => (
            <option key={o.value} value={o.value}>
              Sort: {o.label}
            </option>
          ))}
        </select>

        <div className="flex items-center overflow-hidden rounded-onyx border border-gray-800 bg-[#0b0c0d]">
          <button
            onClick={() => onViewModeChange("grid")}
            className={`p-2 transition-colors ${
              viewMode === "grid"
                ? "bg-brass-400/10 text-brass-300"
                : "text-gray-600 hover:text-gray-300"
            }`}
            title="Grid view"
            aria-label="Grid view"
            aria-pressed={viewMode === "grid"}
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z"
              />
            </svg>
          </button>
          <button
            onClick={() => onViewModeChange("list")}
            className={`p-2 transition-colors ${
              viewMode === "list"
                ? "bg-brass-400/10 text-brass-300"
                : "text-gray-600 hover:text-gray-300"
            }`}
            title="List view"
            aria-label="List view"
            aria-pressed={viewMode === "list"}
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M4 6h16M4 12h16M4 18h16"
              />
            </svg>
          </button>
        </div>
      </div>

      {activeFilters.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {activeFilters.map((f) => (
            <span
              key={f.key}
              className="inline-flex items-center gap-1.5 rounded-full border border-brass-500/25 bg-brass-500/[0.07] px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-brass-300"
            >
              {f.label}
              <button
                onClick={() => removeFilter(f.key)}
                aria-label={`Remove ${f.key} filter`}
                className="transition-colors hover:text-white"
              >
                <XMarkIcon className="h-3 w-3" />
              </button>
            </span>
          ))}
          <button
            onClick={clearAll}
            className="font-mono text-[10px] uppercase tracking-wider text-gray-600 transition-colors hover:text-gray-300"
          >
            Clear all
          </button>
        </div>
      )}

      {total !== undefined && (
        <p className="mt-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          {total} project{total !== 1 ? "s" : ""}
        </p>
      )}
    </motion.div>
  );
};

export default ProjectFilters;
