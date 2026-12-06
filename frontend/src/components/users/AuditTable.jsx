import { motion } from "framer-motion";
import {
  ClockIcon,
  UserIcon,
  GlobeAltIcon,
  ChevronDownIcon,
  ChevronUpIcon,
} from "@heroicons/react/24/outline";
import { ShieldCheckIcon } from "@heroicons/react/24/solid";
import { EmptyState } from "../../layouts";
import { getSeverityColor, getSeverityIcon, formatTimestamp } from "./auditHelpers.jsx";
import AuditPagination from "./AuditPagination";

const detailWell = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-5";

const AuditRow = ({ log, isExpanded, onToggle }) => (
  <>
    <motion.tr
      layout
      className="cursor-pointer border-b border-gray-800/60 transition-colors hover:bg-white/[0.015]"
      onClick={() => onToggle(log.id)}
    >
      <td className="px-6 py-4">
        <div className="flex items-center gap-2 text-sm text-gray-300">
          <ClockIcon className="h-4 w-4 text-gray-500" />
          {formatTimestamp(log.timestamp)}
        </div>
      </td>
      <td className="px-6 py-4">
        <span className="inline-flex items-center gap-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.07] px-3 py-1 font-mono text-[10px] uppercase tracking-eyebrow text-brass-200">
          {log.event_type}
        </span>
      </td>
      <td className="px-6 py-4">
        <div className="flex items-center gap-2 text-sm text-gray-300">
          <UserIcon className="h-4 w-4 text-gray-500" />
          {log.user_id || "System"}
        </div>
      </td>
      <td className="max-w-xs truncate px-6 py-4 text-sm text-gray-300">{log.description}</td>
      <td className="px-6 py-4">
        <span
          className={`inline-flex items-center gap-1 rounded-onyx border px-3 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getSeverityColor(log.severity)}`}
        >
          {getSeverityIcon(log.severity)}
          {log.severity?.toUpperCase()}
        </span>
      </td>
      <td className="px-6 py-4">
        <div className="flex items-center gap-2 text-sm text-gray-400">
          <GlobeAltIcon className="h-4 w-4" />
          {log.ip_address || "N/A"}
        </div>
      </td>
      <td className="px-6 py-4">
        <button
          onClick={(e) => {
            e.stopPropagation();
            onToggle(log.id);
          }}
          aria-label={isExpanded ? "Collapse log details" : "Expand log details"}
          className="text-brass-300 transition-colors hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
        >
          {isExpanded ? (
            <ChevronUpIcon className="h-4 w-4" />
          ) : (
            <ChevronDownIcon className="h-4 w-4" />
          )}
        </button>
      </td>
    </motion.tr>
    {isExpanded && (
      <motion.tr initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2 }}>
        <td colSpan="7" className="bg-[#0b0c0d]/40 px-6 py-4">
          <div className={detailWell}>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Event ID
                </p>
                <p className="font-mono text-sm text-white">{log.id}</p>
              </div>
              <div>
                <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  User Agent
                </p>
                <p className="truncate text-sm text-white">{log.user_agent || "N/A"}</p>
              </div>
              {log.metadata && (
                <div className="col-span-2">
                  <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                    Metadata
                  </p>
                  <pre className="overflow-x-auto rounded-onyx border border-gray-800/70 bg-black/30 p-3 text-xs text-gray-300">
                    {JSON.stringify(log.metadata, null, 2)}
                  </pre>
                </div>
              )}
              {log.integrity_hash && (
                <div className="col-span-2">
                  <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                    Integrity Hash (SHA-256)
                  </p>
                  <p className="break-all font-mono text-xs text-gray-300">{log.integrity_hash}</p>
                </div>
              )}
            </div>
          </div>
        </td>
      </motion.tr>
    )}
  </>
);

const AuditTable = ({
  auditData,
  isLoading,
  expandedLog,
  setExpandedLog,
  limit,
  page,
  setPage,
}) => (
  <div className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
    {isLoading ? (
      <div className="p-12 text-center">
        <div className="mx-auto mb-4 h-12 w-12 animate-spin rounded-full border-2 border-gray-800 border-t-brass-400" />
        <p className="text-sm text-gray-400">Loading audit logs...</p>
      </div>
    ) : !auditData?.logs?.length ? (
      <div className="p-12">
        <EmptyState
          icon={<ShieldCheckIcon className="h-12 w-12" />}
          title="No audit logs found"
          description="Try adjusting your filters"
        />
      </div>
    ) : (
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead className="border-b border-gray-800/80">
            <tr>
              {[
                "Timestamp",
                "Event Type",
                "User",
                "Description",
                "Severity",
                "IP Address",
                "Details",
              ].map((label) => (
                <th
                  key={label}
                  className="px-6 py-4 text-left font-mono text-[10px] uppercase tracking-eyebrow text-gray-500"
                >
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {auditData.logs.map((log) => (
              <AuditRow
                key={log.id}
                log={log}
                isExpanded={expandedLog === log.id}
                onToggle={setExpandedLog}
              />
            ))}
          </tbody>
        </table>
      </div>
    )}

    {auditData?.total > limit && (
      <AuditPagination page={page} setPage={setPage} limit={limit} total={auditData.total} />
    )}
  </div>
);

export default AuditTable;
