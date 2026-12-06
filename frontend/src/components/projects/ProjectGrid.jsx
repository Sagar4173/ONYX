import { AnimatePresence } from "framer-motion";
import {
  FolderIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ArchiveBoxIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import { Button, Skeleton, EmptyState } from "../ui/StyleComponents";
import ProjectCard from "./ProjectCard";
import ProjectRow from "./ProjectRow";

const LoadingGrid = () => (
  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
    {Array.from({ length: 6 }).map((_, i) => (
      <div key={i} className="space-y-3 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
        <Skeleton variant="title" className="!w-3/4" />
        <Skeleton variant="text" className="!w-full" />
        <Skeleton variant="text" className="!w-1/2" />
        <div className="flex items-center gap-2 pt-2">
          <Skeleton className="!h-11 !w-11 !rounded-full" />
          <Skeleton variant="text" className="!w-20" />
        </div>
      </div>
    ))}
  </div>
);

const LoadingList = () => (
  <div className="space-y-2">
    {Array.from({ length: 5 }).map((_, i) => (
      <div
        key={i}
        className="flex items-center gap-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4"
      >
        <Skeleton className="!h-4 !w-4 !rounded" />
        <Skeleton className="!h-3 !w-3 !rounded-full" />
        <div className="flex-1 space-y-1">
          <Skeleton variant="title" className="!w-1/3" />
          <Skeleton variant="text" className="!w-1/2" />
        </div>
        <Skeleton className="!h-4 !w-12" />
        <Skeleton className="!h-4 !w-16" />
        <Skeleton className="!h-4 !w-8" />
      </div>
    ))}
  </div>
);

const ProjectGrid = ({
  projects = [],
  viewMode = "grid",
  pagination,
  onPageChange,
  onPerPageChange,
  selectedIds = new Set(),
  onSelectionChange,
  onView,
  onEdit,
  onDelete,
  onBulkArchive,
  onBulkDelete,
  isLoading,
  isFetching,
  error,
  onRetry,
}) => {
  if (error) {
    return (
      <div className="py-12 text-center">
        <div className="mb-4 inline-flex rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4">
          <FolderIcon className="h-10 w-10 text-red-300" />
        </div>
        <h3 className="mb-2 font-display text-xl text-white">Failed to load projects</h3>
        <p className="mb-4 text-sm text-gray-500">
          {error.message || "An error occurred while fetching projects."}
        </p>
        <Button variant="primary" onClick={onRetry}>
          Try Again
        </Button>
      </div>
    );
  }

  if (isLoading) {
    return viewMode === "grid" ? <LoadingGrid /> : <LoadingList />;
  }

  if (!projects || projects.length === 0) {
    return (
      <EmptyState
        icon={<FolderIcon className="h-12 w-12" />}
        title="No projects found"
        description="Get started by creating your first security scanning project."
        action={
          <Button variant="primary" onClick={() => onView?.({ action: "create" })}>
            Create Project
          </Button>
        }
      />
    );
  }

  const toggleSelect = (id) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onSelectionChange?.(next);
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === projects.length) {
      onSelectionChange?.(new Set());
    } else {
      onSelectionChange?.(new Set(projects.map((p) => p.id)));
    }
  };

  return (
    <div>
      {selectedIds.size > 0 && (
        <div className="sticky top-0 z-10 mb-4 flex items-center justify-between rounded-onyx border border-brass-500/30 bg-[#111314] px-4 py-3">
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
            {selectedIds.size} selected
          </span>
          <div className="flex items-center gap-2">
            {onBulkArchive && (
              <Button
                variant="ghost"
                size="sm"
                leftIcon={<ArchiveBoxIcon className="w-4 h-4" />}
                onClick={() => onBulkArchive(selectedIds)}
              >
                Archive
              </Button>
            )}
            {onBulkDelete && (
              <Button
                variant="danger"
                size="sm"
                leftIcon={<TrashIcon className="w-4 h-4" />}
                onClick={() => onBulkDelete(selectedIds)}
              >
                Delete
              </Button>
            )}
          </div>
        </div>
      )}

      {viewMode === "list" && (
        <div className="mb-2 flex items-center gap-4 px-4 py-2">
          <input
            type="checkbox"
            checked={selectedIds.size === projects.length && projects.length > 0}
            onChange={toggleSelectAll}
            aria-label="Select all projects"
            className="h-4 w-4 cursor-pointer rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
          />
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Select All
          </span>
        </div>
      )}

      <div
        className={
          viewMode === "grid" ? "grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3" : "space-y-1"
        }
      >
        <AnimatePresence mode="popLayout">
          {projects.map((project) =>
            viewMode === "grid" ? (
              <ProjectCard
                key={project.id}
                project={project}
                selected={selectedIds.has(project.id)}
                onSelect={toggleSelect}
                onView={onView}
                onEdit={onEdit}
                onDelete={onDelete}
              />
            ) : (
              <ProjectRow
                key={project.id}
                project={project}
                selected={selectedIds.has(project.id)}
                onSelect={toggleSelect}
                onView={onView}
                onEdit={onEdit}
                onDelete={onDelete}
              />
            )
          )}
        </AnimatePresence>
      </div>

      {isFetching && !isLoading && (
        <div className="flex justify-center py-4">
          <div className="h-5 w-5 animate-spin rounded-full border-2 border-gray-800 border-t-brass-400" />
        </div>
      )}

      {pagination && pagination.totalPages > 1 && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-gray-800/70 pt-4">
          <div className="flex items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-wider text-gray-600">
              Showing {(pagination.page - 1) * pagination.perPage + 1}–
              {Math.min(pagination.page * pagination.perPage, pagination.total)} of{" "}
              {pagination.total}
            </span>
            <select
              value={pagination.perPage}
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
              onClick={() => onPageChange?.(pagination.page - 1)}
              disabled={pagination.page <= 1}
              aria-label="Previous page"
              className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white disabled:cursor-not-allowed disabled:opacity-30"
            >
              <ChevronLeftIcon className="h-4 w-4" />
            </button>
            {Array.from({ length: pagination.totalPages }, (_, i) => i + 1)
              .filter(
                (p) => p === 1 || p === pagination.totalPages || Math.abs(p - pagination.page) <= 1
              )
              .map((p, idx, arr) => (
                <span key={p} className="flex items-center">
                  {idx > 0 && arr[idx - 1] !== p - 1 && (
                    <span className="px-1 font-mono text-[10px] text-gray-700">...</span>
                  )}
                  <button
                    onClick={() => onPageChange?.(p)}
                    className={`h-8 w-8 rounded-onyx font-mono text-xs transition-colors ${
                      p === pagination.page
                        ? "border border-brass-500/30 bg-brass-500/10 text-brass-300"
                        : "text-gray-500 hover:bg-white/[0.04] hover:text-white"
                    }`}
                  >
                    {p}
                  </button>
                </span>
              ))}
            <button
              onClick={() => onPageChange?.(pagination.page + 1)}
              disabled={pagination.page >= pagination.totalPages}
              aria-label="Next page"
              className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white disabled:cursor-not-allowed disabled:opacity-30"
            >
              <ChevronRightIcon className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default ProjectGrid;
