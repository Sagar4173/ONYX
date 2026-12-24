import { motion } from "framer-motion";
import { ChevronLeftIcon, ChevronRightIcon, DocumentTextIcon } from "@heroicons/react/24/outline";
import { Button, Skeleton, EmptyState } from "../ui/StyleComponents";
import ReportListItem from "./ReportListItem";
import ReportGridCard from "./ReportGridCard";

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.04 } },
};

const LoadingList = () => (
  <div className="space-y-3">
    {Array.from({ length: 5 }).map((_, i) => (
      <div
        key={i}
        className="flex items-center gap-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4"
      >
        <Skeleton className="!h-10 !w-10 !rounded-onyx" />
        <div className="flex-1 space-y-2">
          <Skeleton variant="title" className="!w-1/3" />
          <Skeleton variant="text" className="!w-1/2" />
          <Skeleton variant="text" className="!w-1/4" />
        </div>
        <Skeleton variant="button" />
      </div>
    ))}
  </div>
);

const LoadingGrid = () => (
  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
    {Array.from({ length: 6 }).map((_, i) => (
      <div key={i} className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
        <div className="mb-4 flex items-center justify-between">
          <Skeleton className="!h-16 !w-16 !rounded-full" />
          <Skeleton className="!h-5 !w-16 !rounded-full" />
        </div>
        <Skeleton variant="title" className="mb-2 !w-2/3" />
        <Skeleton variant="text" className="mb-3 !w-1/2" />
        <Skeleton variant="text" className="!w-1/4" />
      </div>
    ))}
  </div>
);

const ReportList = ({
  reports,
  pagination,
  onPageChange,
  onPerPageChange,
  isLoading,
  error,
  onRetry,
  viewMode = "list",
}) => {
  if (error) {
    return (
      <div className="py-12 text-center">
        <div className="mb-4 inline-flex rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4">
          <DocumentTextIcon className="h-10 w-10 text-red-300" />
        </div>
        <h3 className="mb-2 font-display text-xl text-white">Failed to load reports</h3>
        <p className="mb-4 text-sm text-gray-500">{error.message || "An error occurred."}</p>
        <Button variant="primary" onClick={onRetry}>
          Try Again
        </Button>
      </div>
    );
  }

  if (isLoading) return viewMode === "grid" ? <LoadingGrid /> : <LoadingList />;

  if (!reports || reports.length === 0) {
    return (
      <EmptyState
        icon={DocumentTextIcon}
        title="No reports found"
        description="Reports will appear here once scans are completed."
      />
    );
  }

  const effectivePagination = pagination
    ? {
        ...pagination,
        totalPages:
          pagination.totalPages ??
          (pagination.total > 0
            ? Math.max(1, Math.ceil(pagination.total / Math.max(pagination.perPage || 1, 1)))
            : 0),
      }
    : null;

  return (
    <div>
      {viewMode === "grid" ? (
        <motion.div
          className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3"
          variants={container}
          initial="hidden"
          animate="show"
        >
          {reports.map((report) => (
            <ReportGridCard key={report.id} report={report} />
          ))}
        </motion.div>
      ) : (
        <motion.div className="space-y-2.5" variants={container} initial="hidden" animate="show">
          {reports.map((report) => (
            <ReportListItem key={report.id} report={report} />
          ))}
        </motion.div>
      )}

      {effectivePagination && effectivePagination.totalPages > 1 && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-gray-800/70 pt-4">
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-wider text-gray-600">
              Showing {(effectivePagination.page - 1) * effectivePagination.perPage + 1}–
              {Math.min(
                effectivePagination.page * effectivePagination.perPage,
                effectivePagination.total
              )}{" "}
              of {effectivePagination.total}
            </span>
            <select
              value={effectivePagination.perPage}
              onChange={(e) => onPerPageChange?.(Number(e.target.value))}
              className="cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-2 py-1 font-mono text-[10px] text-gray-400 focus:border-brass-400/50 focus:outline-none [&>option]:bg-[#0e1011]"
            >
              <option value={12}>12 / page</option>
              <option value={24}>24 / page</option>
              <option value={48}>48 / page</option>
            </select>
          </div>

          <div className="flex items-center gap-1">
            <button
              onClick={() => onPageChange?.(effectivePagination.page - 1)}
              disabled={effectivePagination.page <= 1}
              aria-label="Previous page"
              className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white disabled:opacity-30 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              <ChevronLeftIcon className="h-4 w-4" />
            </button>
            {Array.from({ length: effectivePagination.totalPages }, (_, i) => i + 1)
              .filter(
                (p) =>
                  p === 1 ||
                  p === effectivePagination.totalPages ||
                  Math.abs(p - effectivePagination.page) <= 1
              )
              .map((p, idx, arr) => (
                <span key={p} className="flex items-center">
                  {idx > 0 && arr[idx - 1] !== p - 1 && (
                    <span className="px-1 font-mono text-[10px] text-gray-700">...</span>
                  )}
                  <button
                    onClick={() => onPageChange?.(p)}
                    className={`h-8 w-8 rounded-onyx font-mono text-xs transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                      p === effectivePagination.page
                        ? "border border-brass-500/30 bg-brass-500/10 text-brass-300"
                        : "text-gray-500 hover:bg-white/[0.04] hover:text-white"
                    }`}
                  >
                    {p}
                  </button>
                </span>
              ))}
            <button
              onClick={() => onPageChange?.(effectivePagination.page + 1)}
              disabled={effectivePagination.page >= effectivePagination.totalPages}
              aria-label="Next page"
              className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white disabled:opacity-30 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              <ChevronRightIcon className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default ReportList;
