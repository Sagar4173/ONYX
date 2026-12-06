import { motion } from "framer-motion";
import {
  MagnifyingGlassIcon,
  FunnelIcon,
  ChevronDownIcon,
  ChevronUpIcon,
} from "@heroicons/react/24/outline";
import { eventTypes, severityLevels } from "./auditHelpers.jsx";

const sectionAnim = {
  hidden: { opacity: 0 },
  show: { transition: { staggerChildren: 0.05 } },
};
const filterItem = { hidden: { opacity: 0, y: 8 }, show: { opacity: 1, y: 0 } };

const inputClass =
  "w-full rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-4 py-2 text-sm text-white transition-colors placeholder:text-gray-600 focus:border-brass-500/50 focus:outline-none focus:ring-1 focus:ring-brass-500/40";
const labelClass = "mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";

const AuditFilters = ({ filters, setFilters, showFilters, setShowFilters, usersData }) => (
  <div className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
    <div className="flex flex-col gap-3 lg:flex-row lg:gap-4">
      <div className="relative flex-1">
        <MagnifyingGlassIcon className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500 lg:left-4 lg:h-5 lg:w-5" />
        <input
          type="text"
          placeholder="Search logs..."
          value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value })}
          className="w-full rounded-onyx border border-gray-800/80 bg-[#0b0c0d] py-2.5 pl-10 pr-4 text-sm text-white transition-colors placeholder:text-gray-600 focus:border-brass-500/50 focus:outline-none focus:ring-1 focus:ring-brass-500/40 lg:pl-12 lg:py-3"
        />
      </div>

      <button
        onClick={() => setShowFilters(!showFilters)}
        className="flex items-center justify-center gap-2 rounded-onyx border border-brass-500/30 bg-brass-500/[0.08] px-4 py-2.5 text-sm text-brass-200 transition-colors hover:bg-brass-500/[0.14] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] lg:px-6 lg:py-3"
      >
        <FunnelIcon className="h-4 w-4 lg:h-5 lg:w-5" />
        <span>Filters</span>
        {showFilters ? (
          <ChevronUpIcon className="h-3.5 w-3.5 lg:h-4 lg:w-4" />
        ) : (
          <ChevronDownIcon className="h-3.5 w-3.5 lg:h-4 lg:w-4" />
        )}
      </button>
    </div>

    {showFilters && (
      <motion.div
        variants={sectionAnim}
        initial="hidden"
        animate="show"
        className="mt-4 grid grid-cols-1 gap-4 border-t border-gray-800/80 pt-4 md:grid-cols-2 lg:grid-cols-4"
      >
        <motion.div variants={filterItem}>
          <label className={labelClass}>Event Types</label>
          <select
            multiple
            value={filters.event_types}
            onChange={(e) =>
              setFilters({
                ...filters,
                event_types: Array.from(e.target.selectedOptions, (option) => option.value),
              })
            }
            className={inputClass}
            size="5"
          >
            {eventTypes.map((type) => (
              <option key={type.value} value={type.value}>
                {type.label}
              </option>
            ))}
          </select>
        </motion.div>

        <motion.div variants={filterItem}>
          <label className={labelClass}>Users</label>
          <select
            multiple
            value={filters.users}
            onChange={(e) =>
              setFilters({
                ...filters,
                users: Array.from(e.target.selectedOptions, (option) => option.value),
              })
            }
            className={inputClass}
            size="5"
          >
            {usersData?.users?.map((user) => (
              <option key={user} value={user}>
                {user}
              </option>
            ))}
          </select>
        </motion.div>

        <motion.div variants={filterItem}>
          <label className={labelClass}>Start Date</label>
          <input
            type="datetime-local"
            value={filters.start_date}
            onChange={(e) => setFilters({ ...filters, start_date: e.target.value })}
            className={inputClass}
          />
          <label className={`${labelClass} mt-2`}>End Date</label>
          <input
            type="datetime-local"
            value={filters.end_date}
            onChange={(e) => setFilters({ ...filters, end_date: e.target.value })}
            className={inputClass}
          />
        </motion.div>

        <motion.div variants={filterItem}>
          <label className={labelClass}>Severity</label>
          <select
            value={filters.severity}
            onChange={(e) => setFilters({ ...filters, severity: e.target.value })}
            className={inputClass}
          >
            <option value="">All Severities</option>
            {severityLevels.map((level) => (
              <option key={level} value={level}>
                {level.toUpperCase()}
              </option>
            ))}
          </select>
        </motion.div>
      </motion.div>
    )}
  </div>
);

export default AuditFilters;
