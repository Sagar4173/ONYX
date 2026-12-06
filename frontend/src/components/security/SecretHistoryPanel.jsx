import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowPathIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  ShieldExclamationIcon,
  CheckCircleIcon,
  XCircleIcon,
  ChartBarIcon,
} from "@heroicons/react/24/outline";
import { secretHistoryAPI } from "../../services/api";

const PANEL = "rounded-panel border border-gray-800/80 bg-[#0e1011]";

const statusStyles = {
  active: "border-red-500/25 bg-red-500/[0.07] text-red-300",
  resolved: "border-green-500/25 bg-green-500/[0.07] text-green-400",
  dismissed: "border-gray-700 bg-gray-800/40 text-gray-400",
};

const severityColors = {
  critical: "text-red-300",
  high: "text-orange-300",
  medium: "text-brass-300",
  low: "text-blue-300",
};

const INPUT_CLASSES =
  "w-56 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-gray-200 placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30";

function StatusBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
        statusStyles[status] || statusStyles.dismissed
      }`}
    >
      {status === "active" && <ShieldExclamationIcon className="mr-1 h-3 w-3" />}
      {status === "resolved" && <CheckCircleIcon className="mr-1 h-3 w-3" />}
      {status === "dismissed" && <XCircleIcon className="mr-1 h-3 w-3" />}
      {status}
    </span>
  );
}

function SeverityIcon({ severity }) {
  return (
    <span
      className={`inline-flex items-center ${severityColors[severity] || severityColors.medium}`}
    >
      <ShieldExclamationIcon className="h-4 w-4" />
    </span>
  );
}

function SummaryTile({ label, value, tone }) {
  return (
    <div className={`${PANEL} p-4`}>
      <div className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">{label}</div>
      <div className={`mt-1 font-display text-2xl leading-none ${tone}`}>{value}</div>
    </div>
  );
}

export default function SecretHistoryPanel({ projectName: propProjectName }) {
  const queryClient = useQueryClient();
  const [inputProject, setInputProject] = useState(propProjectName || "");
  const [projectName, setProjectName] = useState(propProjectName || "");
  const [filter, setFilter] = useState("active");
  const [page, setPage] = useState(0);
  const pageSize = 20;

  const {
    data: listData,
    isLoading: listLoading,
    error: listError,
    refetch: refetchList,
  } = useQuery({
    queryKey: ["secret-history", projectName, filter, page],
    queryFn: () =>
      secretHistoryAPI.list(projectName, {
        limit: pageSize,
        offset: page * pageSize,
        status: filter !== "all" ? filter : undefined,
      }),
    enabled: !!projectName,
  });

  const { data: summaryData, isLoading: summaryLoading } = useQuery({
    queryKey: ["secret-history-summary", projectName],
    queryFn: () => secretHistoryAPI.summary(projectName),
    enabled: !!projectName,
  });

  const { data: trendsData } = useQuery({
    queryKey: ["secret-history-trends", projectName],
    queryFn: () => secretHistoryAPI.trends(projectName, 14),
    enabled: !!projectName,
  });

  const updateMutation = useMutation({
    mutationFn: ({ recordId, status }) => secretHistoryAPI.updateStatus(recordId, status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["secret-history"] });
      queryClient.invalidateQueries({ queryKey: ["secret-history-summary"] });
    },
  });

  const records = listData?.records || [];
  const total = listData?.total || 0;
  const totalPages = Math.ceil(total / pageSize);

  const filters = ["all", "active", "resolved", "dismissed"];

  if (!projectName) {
    return (
      <div className={`${PANEL} flex flex-col items-center justify-center px-6 py-16 text-center`}>
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-onyx border border-brass-500/20 bg-brass-500/[0.05]">
          <EyeIcon className="h-7 w-7 text-brass-300" />
        </div>
        <h2 className="font-display text-2xl text-white">Secret History</h2>
        <p className="mt-1 text-sm text-gray-500">
          Enter a project name to view its secret scanning history
        </p>
        <div className="mt-5 flex gap-2">
          <input
            type="text"
            value={inputProject}
            onChange={(e) => setInputProject(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && setProjectName(inputProject)}
            placeholder="Project name..."
            className={INPUT_CLASSES}
          />
          <button
            onClick={() => setProjectName(inputProject)}
            disabled={!inputProject.trim()}
            className="rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
          >
            Load
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        {summaryLoading ? (
          <div className={`${PANEL} col-span-full flex items-center justify-center p-8`}>
            <div className="h-6 w-6 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
          </div>
        ) : (
          <>
            <SummaryTile label="Total" value={summaryData?.total || 0} tone="text-white" />
            <SummaryTile label="Active" value={summaryData?.active || 0} tone="text-red-300" />
            <SummaryTile
              label="Resolved"
              value={summaryData?.resolved || 0}
              tone="text-green-400"
            />
            <SummaryTile
              label="Dismissed"
              value={summaryData?.dismissed || 0}
              tone="text-gray-400"
            />
          </>
        )}
      </div>

      {/* Trends Chart */}
      {trendsData?.trends?.length > 0 && (
        <div className={`${PANEL} p-5`}>
          <div className="mb-4 flex items-center gap-2">
            <ChartBarIcon className="h-4 w-4 text-brass-300" />
            <h3 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Secret Trends (Last 14 Days)
            </h3>
          </div>
          <div className="flex items-end gap-1" style={{ height: "80px" }}>
            {trendsData.trends.map((point, i) => {
              const maxActive = Math.max(...trendsData.trends.map((t) => t.total_active), 1);
              const heightPct = (point.total_active / maxActive) * 100;
              return (
                <div
                  key={i}
                  className="group relative flex flex-1 flex-col items-center"
                  title={`${point.date}: ${point.total_active} active`}
                >
                  <div
                    className="w-full rounded-t bg-red-500/60 transition-colors group-hover:bg-red-400"
                    style={{ height: `${Math.max(heightPct, 2)}%` }}
                  />
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Filter Tabs */}
      <div className="flex flex-wrap items-center gap-2">
        {filters.map((f) => (
          <button
            key={f}
            onClick={() => {
              setFilter(f);
              setPage(0);
            }}
            className={`rounded-onyx border px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
              filter === f
                ? "border-brass-500/35 bg-brass-500/10 text-brass-200"
                : "border-gray-800 bg-[#0b0c0d] text-gray-500 hover:border-gray-700 hover:text-gray-300"
            }`}
          >
            {f.charAt(0).toUpperCase() + f.slice(1)}
          </button>
        ))}
        <button
          onClick={() => refetchList()}
          aria-label="Refresh secret history"
          className="ml-auto rounded-onyx border border-gray-800 bg-[#0b0c0d] p-1.5 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <ArrowPathIcon className="h-4 w-4" />
        </button>
      </div>

      {/* Secret Records */}
      {listLoading ? (
        <div className={`${PANEL} flex items-center justify-center py-16`}>
          <div className="h-6 w-6 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
        </div>
      ) : listError ? (
        <div className="flex items-start gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4 text-sm text-red-300">
          <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
          <span>Failed to load secret history: {listError.message}</span>
        </div>
      ) : records.length === 0 ? (
        <div className={`${PANEL} flex flex-col items-center justify-center py-12 text-center`}>
          <EyeIcon className="h-12 w-12 text-gray-600" />
          <p className="mt-3 text-sm text-gray-400">No secrets found</p>
          <p className="text-xs text-gray-600">Secrets detected during scans will appear here</p>
        </div>
      ) : (
        <>
          <div className={`${PANEL} overflow-hidden`}>
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead>
                  <tr className="border-b border-gray-800/80 bg-[#0b0c0d]">
                    {["Type", "File", "Line", "Status", "Seen", "Last Seen", "Action"].map(
                      (label) => (
                        <th
                          key={label}
                          className={`px-4 py-3 font-mono text-[9px] font-normal uppercase tracking-wider text-gray-500 ${
                            label === "Action" ? "text-right" : "text-left"
                          }`}
                        >
                          {label}
                        </th>
                      )
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800/60">
                  {records.map((rec) => (
                    <tr key={rec.id} className="transition-colors hover:bg-white/[0.02]">
                      <td className="whitespace-nowrap px-4 py-3">
                        <div className="flex items-center gap-2">
                          <SeverityIcon severity={rec.severity} />
                          <span className="text-sm font-medium text-white">{rec.secret_type}</span>
                        </div>
                      </td>
                      <td className="max-w-[200px] truncate px-4 py-3 font-mono text-[11px] text-gray-400">
                        <span title={rec.file_path}>{rec.file_path}</span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-gray-500">
                        {rec.line_number}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <StatusBadge status={rec.status} />
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-gray-500">
                        {rec.appearance_count}x
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-gray-500">
                        {new Date(rec.last_seen_at).toLocaleDateString()}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        {rec.status === "active" && (
                          <div className="flex justify-end gap-1">
                            <button
                              onClick={() =>
                                updateMutation.mutate({ recordId: rec.id, status: "resolved" })
                              }
                              className="rounded border border-transparent p-1 text-green-400 transition-colors hover:border-green-500/25 hover:bg-green-500/[0.07] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                              title="Mark resolved"
                            >
                              <CheckCircleIcon className="h-4 w-4" />
                            </button>
                            <button
                              onClick={() =>
                                updateMutation.mutate({ recordId: rec.id, status: "dismissed" })
                              }
                              className="rounded border border-transparent p-1 text-gray-500 transition-colors hover:border-gray-700 hover:bg-white/[0.04] hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                              title="Dismiss"
                            >
                              <XCircleIcon className="h-4 w-4" />
                            </button>
                          </div>
                        )}
                        {rec.status === "resolved" && (
                          <button
                            onClick={() =>
                              updateMutation.mutate({ recordId: rec.id, status: "active" })
                            }
                            className="rounded border border-transparent p-1 text-red-300 transition-colors hover:border-red-500/25 hover:bg-red-500/[0.07] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                            title="Reopen"
                          >
                            <ShieldExclamationIcon className="h-4 w-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                Showing {page * pageSize + 1}-{Math.min((page + 1) * pageSize, total)} of {total}
              </span>
              <div className="flex gap-1.5">
                <button
                  onClick={() => setPage(Math.max(0, page - 1))}
                  disabled={page === 0}
                  className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1 text-sm text-gray-400 transition-colors hover:border-gray-700 hover:text-white disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                >
                  Previous
                </button>
                <button
                  onClick={() => setPage(Math.min(totalPages - 1, page + 1))}
                  disabled={page >= totalPages - 1}
                  className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1 text-sm text-gray-400 transition-colors hover:border-gray-700 hover:text-white disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
