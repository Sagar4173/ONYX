import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowPathIcon,
  ChartBarIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  ShieldExclamationIcon,
} from "@heroicons/react/24/outline";

import { getApiErrorMessage, projectsAPI, secretHistoryAPI } from "../../services/api";
import SecretResponseModal from "./SecretResponseModal";
import { RESPONSE_STATUSES, responseStatusMeta } from "./secretResponseHelpers";

const PANEL = "rounded-panel border border-gray-800/80 bg-[#0e1011]";

const detectionStyles = {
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
  "w-64 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-gray-200 placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30";

const LABEL_CLASSES = "mb-1.5 block font-mono text-[9px] uppercase tracking-wider text-gray-500";

function DetectionBadge({ status }) {
  const label = status ? status.charAt(0).toUpperCase() + status.slice(1) : "Unknown";
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
        detectionStyles[status] || detectionStyles.dismissed
      }`}
    >
      {status === "active" && <ShieldExclamationIcon className="mr-1 h-3 w-3" />}
      {label}
    </span>
  );
}

function ResponseBadge({ status }) {
  const meta = responseStatusMeta(status);
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${meta.className}`}
    >
      {meta.shortLabel}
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

function PanelSpinner({ label = "Loading secret history" }) {
  return (
    <div className={`${PANEL} flex items-center justify-center py-16`}>
      <div className="h-6 w-6 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
      <span className="sr-only">{label}</span>
    </div>
  );
}

function PanelError({ error, fallback }) {
  return (
    <div className="flex items-start gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4 text-sm text-red-300">
      <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
      <span>{getApiErrorMessage(error, fallback)}</span>
    </div>
  );
}

export default function SecretHistoryPanel() {
  const queryClient = useQueryClient();
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [responseFilter, setResponseFilter] = useState("all");
  const [activeOnly, setActiveOnly] = useState(false);
  const [page, setPage] = useState(0);
  const [selectedRecordId, setSelectedRecordId] = useState(null);
  const pageSize = 20;

  const projectsQuery = useQuery({
    queryKey: ["projects", "secret-history"],
    queryFn: () => projectsAPI.getProjects({ limit: 100 }),
    retry: false,
  });
  const projects = projectsQuery.data?.projects;
  const projectOptions = projects || [];

  useEffect(() => {
    if (selectedProjectId) return;
    const firstProject = projects?.[0];
    if (firstProject?.id) setSelectedProjectId(String(firstProject.id));
  }, [projects, selectedProjectId]);

  const listQuery = useQuery({
    queryKey: ["secret-history", selectedProjectId, responseFilter, activeOnly, page],
    queryFn: () =>
      secretHistoryAPI.list(selectedProjectId, {
        limit: pageSize,
        offset: page * pageSize,
        status: activeOnly ? "active" : undefined,
        responseStatus: responseFilter === "all" ? undefined : responseFilter,
      }),
    enabled: Boolean(selectedProjectId),
    retry: false,
  });

  const summaryQuery = useQuery({
    queryKey: ["secret-history-summary", selectedProjectId],
    queryFn: () => secretHistoryAPI.summary(selectedProjectId),
    enabled: Boolean(selectedProjectId),
    retry: false,
  });

  const trendsQuery = useQuery({
    queryKey: ["secret-history-trends", selectedProjectId],
    queryFn: () => secretHistoryAPI.trends(selectedProjectId, 14),
    enabled: Boolean(selectedProjectId),
    retry: false,
  });

  const detailQuery = useQuery({
    queryKey: ["secret-history-record", selectedProjectId, selectedRecordId],
    queryFn: () => secretHistoryAPI.getRecord(selectedRecordId),
    enabled: Boolean(selectedRecordId),
    retry: false,
  });

  const updateMutation = useMutation({
    mutationFn: ({ recordId, payload }) => secretHistoryAPI.updateResponse(recordId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["secret-history"] });
      queryClient.invalidateQueries({ queryKey: ["secret-history-summary"] });
      queryClient.invalidateQueries({ queryKey: ["secret-history-trends"] });
      queryClient.invalidateQueries({
        queryKey: ["secret-history-record", selectedProjectId, selectedRecordId],
      });
    },
  });

  const closeModal = useCallback(() => {
    setSelectedRecordId(null);
    updateMutation.reset();
  }, [updateMutation]);

  const records = listQuery.data?.records || [];
  const total = listQuery.data?.total || 0;
  const totalPages = Math.ceil(total / pageSize);
  const summary = summaryQuery.data;
  const responseCounts = summary?.responses || {};

  const handleProjectChange = (event) => {
    setSelectedProjectId(event.target.value);
    setPage(0);
  };

  const handleResponseFilter = (value) => {
    setResponseFilter(value);
    setPage(0);
  };

  const handleActiveOnly = (event) => {
    setActiveOnly(event.target.checked);
    setPage(0);
  };

  return (
    <div className="space-y-6">
      <div className={`${PANEL} flex flex-wrap items-end gap-4 p-4`}>
        <div>
          <label htmlFor="secret-history-project" className={LABEL_CLASSES}>
            Project
          </label>
          <select
            id="secret-history-project"
            value={selectedProjectId}
            onChange={handleProjectChange}
            disabled={projectsQuery.isLoading || projectOptions.length === 0}
            className={INPUT_CLASSES}
          >
            {projectOptions.length === 0 && <option value="">No projects</option>}
            {projectOptions.map((project) => (
              <option key={project.id} value={String(project.id)}>
                {project.name}
              </option>
            ))}
          </select>
        </div>
        <p className="max-w-md text-xs leading-relaxed text-gray-500">
          Detection state is updated automatically by scans. Response state is the human decision,
          evidence, and timeline for each secret.
        </p>
        {selectedProjectId && (
          <button
            type="button"
            onClick={() => {
              listQuery.refetch();
              summaryQuery.refetch();
              trendsQuery.refetch();
            }}
            aria-label="Refresh secret history"
            className="ml-auto rounded-onyx border border-gray-800 bg-[#0b0c0d] p-2 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
          >
            <ArrowPathIcon className="h-4 w-4" />
          </button>
        )}
      </div>

      {projectsQuery.isLoading ? (
        <PanelSpinner label="Loading projects" />
      ) : projectsQuery.error ? (
        <PanelError error={projectsQuery.error} fallback="Failed to load projects" />
      ) : projectOptions.length === 0 ? (
        <div
          className={`${PANEL} flex flex-col items-center justify-center px-6 py-16 text-center`}
        >
          <EyeIcon className="h-12 w-12 text-gray-600" />
          <h2 className="mt-3 font-display text-xl text-white">No projects available</h2>
          <p className="mt-1 text-sm text-gray-500">
            Create a project and run a scan to start collecting secret history.
          </p>
        </div>
      ) : !selectedProjectId ? null : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {RESPONSE_STATUSES.map((status) => {
              const meta = responseStatusMeta(status);
              return (
                <SummaryTile
                  key={status}
                  label={meta.label}
                  value={responseCounts[status] || 0}
                  tone={meta.tone}
                />
              );
            })}
          </div>

          <div
            className={`${PANEL} flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 font-mono text-[10px] uppercase tracking-wider text-gray-500`}
          >
            <span>
              Detections total: <span className="text-gray-200">{summary?.total || 0}</span>
            </span>
            <span>
              Active: <span className="text-red-300">{summary?.active || 0}</span>
            </span>
            <span>
              Resolved: <span className="text-green-400">{summary?.resolved || 0}</span>
            </span>
            <span>
              Legacy dismissed: <span className="text-gray-300">{summary?.dismissed || 0}</span>
            </span>
          </div>

          {trendsQuery.data?.trends?.length > 0 && (
            <div className={`${PANEL} p-5`}>
              <div className="mb-4 flex items-center gap-2">
                <ChartBarIcon className="h-4 w-4 text-brass-300" />
                <h3 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Secret Trends (Last 14 Days)
                </h3>
              </div>
              <div className="flex items-end gap-1" style={{ height: "80px" }}>
                {trendsQuery.data.trends.map((point, index) => {
                  const maxActive = Math.max(
                    ...trendsQuery.data.trends.map((item) => item.total_active),
                    1
                  );
                  const heightPct = (point.total_active / maxActive) * 100;
                  return (
                    <div
                      key={`${point.date}-${index}`}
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

          <div className="flex flex-wrap items-center gap-2">
            {["all", ...RESPONSE_STATUSES].map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => handleResponseFilter(value)}
                className={`rounded-onyx border px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                  responseFilter === value
                    ? "border-brass-500/35 bg-brass-500/10 text-brass-200"
                    : "border-gray-800 bg-[#0b0c0d] text-gray-500 hover:border-gray-700 hover:text-gray-300"
                }`}
              >
                {value === "all" ? "All responses" : responseStatusMeta(value).shortLabel}
              </button>
            ))}
            <label className="ml-auto flex cursor-pointer items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-gray-500">
              <input
                type="checkbox"
                checked={activeOnly}
                onChange={handleActiveOnly}
                className="h-3.5 w-3.5 rounded border-gray-700 bg-[#0b0c0d] text-brass-400 focus:ring-brass-400/40"
              />
              Active detections only
            </label>
          </div>

          {listQuery.isLoading ? (
            <PanelSpinner />
          ) : listQuery.error ? (
            <PanelError error={listQuery.error} fallback="Failed to load secret history" />
          ) : records.length === 0 ? (
            <div className={`${PANEL} flex flex-col items-center justify-center py-12 text-center`}>
              <EyeIcon className="h-12 w-12 text-gray-600" />
              <p className="mt-3 text-sm text-gray-400">No secrets match this view</p>
              <p className="text-xs text-gray-600">
                Change the response filter or run a scan to detect secrets.
              </p>
            </div>
          ) : (
            <>
              <div className={`${PANEL} overflow-hidden`}>
                <div className="overflow-x-auto">
                  <table className="min-w-full">
                    <thead>
                      <tr className="border-b border-gray-800/80 bg-[#0b0c0d]">
                        {[
                          "Type",
                          "File",
                          "Line",
                          "Detection",
                          "Response",
                          "Seen",
                          "Last Seen",
                          "Action",
                        ].map((label) => (
                          <th
                            key={label}
                            className={`px-4 py-3 font-mono text-[9px] font-normal uppercase tracking-wider text-gray-500 ${
                              label === "Action" ? "text-right" : "text-left"
                            }`}
                          >
                            {label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-800/60">
                      {records.map((record) => (
                        <tr key={record.id} className="transition-colors hover:bg-white/[0.02]">
                          <td className="whitespace-nowrap px-4 py-3">
                            <div className="flex items-center gap-2">
                              <SeverityIcon severity={record.severity} />
                              <span className="text-sm font-medium text-white">
                                {record.secret_type}
                              </span>
                            </div>
                          </td>
                          <td className="max-w-[200px] truncate px-4 py-3 font-mono text-[11px] text-gray-400">
                            <span title={record.file_path}>{record.file_path}</span>
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-gray-500">
                            {record.line_number}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3">
                            <DetectionBadge status={record.status} />
                          </td>
                          <td className="whitespace-nowrap px-4 py-3">
                            <ResponseBadge status={record.response_status} />
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-gray-500">
                            {record.appearance_count}x
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-gray-500">
                            {new Date(record.last_seen_at).toLocaleDateString()}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            <button
                              type="button"
                              onClick={() => setSelectedRecordId(record.id)}
                              aria-label={`Review ${record.secret_type} in ${record.file_path}`}
                              className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1 text-xs text-gray-300 transition-colors hover:border-brass-500/30 hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                            >
                              Review
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {totalPages > 1 && (
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                    Showing {page * pageSize + 1}-{Math.min((page + 1) * pageSize, total)} of{" "}
                    {total}
                  </span>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => setPage(Math.max(0, page - 1))}
                      disabled={page === 0}
                      className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1 text-sm text-gray-400 transition-colors hover:border-gray-700 hover:text-white disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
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
        </>
      )}

      <SecretResponseModal
        isOpen={Boolean(selectedRecordId)}
        onClose={closeModal}
        detail={detailQuery.data}
        isLoading={detailQuery.isLoading}
        error={detailQuery.error || updateMutation.error}
        canRespond={detailQuery.data?.can_respond || false}
        onSubmit={(payload) => updateMutation.mutate({ recordId: selectedRecordId, payload })}
        isPending={updateMutation.isPending}
      />
    </div>
  );
}
