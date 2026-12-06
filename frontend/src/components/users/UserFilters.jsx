import { motion, AnimatePresence } from "framer-motion";
import { MagnifyingGlassIcon } from "@heroicons/react/24/outline";

const ROLE_OPTIONS = ["admin", "security_manager", "developer", "viewer"];
const STATUS_OPTIONS = ["active", "inactive", "suspended", "pending_verification"];

const formatLabel = (value) => {
  if (value === "security_manager") return "Security Mgr";
  if (value === "pending_verification") return "Pending";
  return value.charAt(0).toUpperCase() + value.slice(1);
};

const pillColors = {
  active: "border-green-500/30 bg-green-500/[0.08] text-green-300",
  inactive: "border-gray-700 bg-gray-800/40 text-gray-300",
  suspended: "border-red-500/30 bg-red-500/[0.08] text-red-300",
  pending_verification: "border-orange-500/30 bg-orange-500/[0.08] text-orange-300",
  admin: "border-red-500/30 bg-red-500/[0.08] text-red-300",
  security_manager: "border-orange-500/30 bg-orange-500/[0.08] text-orange-300",
  developer: "border-brass-500/30 bg-brass-500/[0.08] text-brass-200",
  viewer: "border-gray-700 bg-gray-800/40 text-gray-300",
};

const idlePill = "border-transparent text-gray-400 hover:text-gray-200";
const activePill = "border-brass-500/30 bg-brass-500/[0.08] text-brass-200";

const UserFilters = ({
  searchQuery,
  setSearchQuery,
  filters,
  setFilters,
  selectedUsers,
  setSelectedUsers,
}) => (
  <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
    <div className="flex flex-col gap-4 lg:flex-row">
      <div className="flex-1">
        <div className="relative">
          <MagnifyingGlassIcon className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-gray-500" />
          <input
            type="text"
            placeholder="Search users..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-onyx border border-gray-800/80 bg-[#0b0c0d] py-2.5 pl-10 pr-4 text-sm text-white transition-colors placeholder:text-gray-600 focus:border-brass-500/50 focus:outline-none focus:ring-1 focus:ring-brass-500/40"
          />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">Role</span>
        <div className="flex gap-1">
          <button
            onClick={() => setFilters((prev) => ({ ...prev, role: "" }))}
            className={`rounded-onyx border px-2.5 py-1 text-xs font-medium transition-colors ${
              !filters.role ? activePill : idlePill
            }`}
          >
            All
          </button>
          {ROLE_OPTIONS.map((role) => (
            <button
              key={role}
              onClick={() => setFilters((prev) => ({ ...prev, role }))}
              className={`rounded-onyx border px-2.5 py-1 text-xs font-medium transition-colors ${
                filters.role === role ? pillColors[role] : idlePill
              }`}
            >
              {formatLabel(role)}
            </button>
          ))}
        </div>
        <span className="ml-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Status
        </span>
        <div className="flex gap-1">
          <button
            onClick={() => setFilters((prev) => ({ ...prev, status: "" }))}
            className={`rounded-onyx border px-2.5 py-1 text-xs font-medium transition-colors ${
              !filters.status ? activePill : idlePill
            }`}
          >
            All
          </button>
          {STATUS_OPTIONS.map((status) => (
            <button
              key={status}
              onClick={() => setFilters((prev) => ({ ...prev, status }))}
              className={`rounded-onyx border px-2.5 py-1 text-xs font-medium transition-colors ${
                filters.status === status ? pillColors[status] : idlePill
              }`}
            >
              {formatLabel(status)}
            </button>
          ))}
        </div>
      </div>
    </div>

    <AnimatePresence>
      {selectedUsers.length > 0 && (
        <motion.div
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: "auto" }}
          exit={{ opacity: 0, height: 0 }}
          className="mt-4 overflow-hidden"
        >
          <div className="rounded-onyx border border-brass-500/30 bg-brass-500/[0.06] p-3">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-200">
                {selectedUsers.length} user(s) selected
              </span>
              <div className="flex space-x-2">
                <button className="rounded-onyx bg-brass-400 px-3 py-1 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/50 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]">
                  Bulk Actions
                </button>
                <button
                  onClick={() => setSelectedUsers([])}
                  className="rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-3 py-1 text-sm text-gray-300 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                >
                  Clear
                </button>
              </div>
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  </div>
);

export default UserFilters;
