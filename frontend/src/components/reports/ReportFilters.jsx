import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { MagnifyingGlassIcon, XMarkIcon } from "@heroicons/react/24/outline";

const statusOptions = [
  { value: "", label: "All Statuses" },
  { value: "completed", label: "Completed" },
  { value: "partial", label: "Partial" },
  { value: "running", label: "Running" },
  { value: "pending", label: "Pending" },
  { value: "failed", label: "Failed" },
];

const sortOptions = [
  { value: "newest", label: "Newest First" },
  { value: "oldest", label: "Oldest First" },
];

const selectClasses =
  "h-10 cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 text-sm text-gray-300 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011] [&>option]:text-gray-200";

const ReportFilters = ({ filters, onFilterChange, sort, onSortChange, total }) => {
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
            placeholder="Search reports by project or repo..."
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

        <select
          value={sort}
          onChange={(e) => onSortChange(e.target.value)}
          aria-label="Sort reports"
          className={`${selectClasses} min-w-[130px] flex-1 sm:flex-none`}
        >
          {sortOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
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
                onClick={() => onFilterChange({ ...filters, [f.key]: "" })}
                aria-label={`Remove ${f.key} filter`}
                className="transition-colors hover:text-white"
              >
                <XMarkIcon className="h-3 w-3" />
              </button>
            </span>
          ))}
          <button
            onClick={() => {
              onFilterChange({ search: "", status: "" });
              setSearchInput("");
            }}
            className="font-mono text-[10px] uppercase tracking-wider text-gray-600 transition-colors hover:text-gray-300"
          >
            Clear all
          </button>
        </div>
      )}

      {total !== undefined && (
        <p className="mt-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          {total} report{total !== 1 ? "s" : ""}
        </p>
      )}
    </motion.div>
  );
};

export default ReportFilters;
