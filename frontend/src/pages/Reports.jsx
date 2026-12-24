import { motion } from "framer-motion";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowPathIcon,
  DocumentTextIcon,
  Bars3Icon,
  Squares2X2Icon,
} from "@heroicons/react/24/outline";
import { Button } from "../components/ui/StyleComponents";
import { PageContainer, PageHeader } from "../layouts/UIComponents";
import { reportsAPI } from "../services/api";
import ReportFilters from "../components/reports/ReportFilters";
import ReportList from "../components/reports/ReportList";

const Reports = () => {
  const [viewMode, setViewMode] = useState("list");
  const [filters, setFilters] = useState({ search: "", status: "" });
  const [sort, setSort] = useState("newest");
  const [pagination, setPagination] = useState({ page: 1, perPage: 24 });

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["reports", filters, sort, pagination.page, pagination.perPage],
    queryFn: () =>
      reportsAPI.getReports({
        ...filters,
        sort_by: "created_at",
        sort_order: sort === "newest" ? "desc" : "asc",
        page: pagination.page,
        per_page: pagination.perPage,
      }),
    staleTime: 0,
    refetchOnMount: "always",
    refetchInterval: 10000,
  });

  const reports = data?.reports ?? (Array.isArray(data) ? data : []);
  const paginationInfo = useMemo(() => {
    const p = data?.pagination || {};
    const perPage = p.per_page ?? p.limit ?? pagination.perPage;
    const total = p.total ?? reports.length;
    const totalPages =
      p.total_pages ?? (total > 0 ? Math.max(1, Math.ceil(total / Math.max(perPage, 1))) : 0);
    const page =
      p.page ?? (p.skip != null && perPage ? Math.floor(p.skip / perPage) + 1 : pagination.page);
    return { page, perPage, total, totalPages };
  }, [data, pagination.page, pagination.perPage, reports.length]);

  const handleFilterChange = (next) => {
    setFilters(next);
    setPagination((p) => ({ ...p, page: 1 }));
  };

  const handleSortChange = (next) => {
    setSort(next);
    setPagination((p) => ({ ...p, page: 1 }));
  };

  return (
    <PageContainer>
      <PageHeader
        title="Scan Reports"
        description="View detailed security scan results"
        icon={DocumentTextIcon}
        breadcrumb={["Reports"]}
        actions={
          <div className="flex items-center gap-2">
            <div className="flex rounded-onyx border border-gray-800/80 bg-[#0b0c0d] p-0.5">
              <button
                onClick={() => setViewMode("list")}
                className={`rounded-[7px] p-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                  viewMode === "list"
                    ? "bg-brass-400/10 text-brass-300"
                    : "text-gray-600 hover:text-gray-300"
                }`}
                title="List view"
                aria-label="List view"
                aria-pressed={viewMode === "list"}
              >
                <Bars3Icon className="h-4 w-4" />
              </button>
              <button
                onClick={() => setViewMode("grid")}
                className={`rounded-[7px] p-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                  viewMode === "grid"
                    ? "bg-brass-400/10 text-brass-300"
                    : "text-gray-600 hover:text-gray-300"
                }`}
                title="Grid view"
                aria-label="Grid view"
                aria-pressed={viewMode === "grid"}
              >
                <Squares2X2Icon className="h-4 w-4" />
              </button>
            </div>
            <Button
              variant="ghost"
              leftIcon={<ArrowPathIcon className="w-4 h-4" />}
              onClick={refetch}
              isLoading={isFetching}
            >
              Refresh
            </Button>
          </div>
        }
      />

      <motion.div
        initial="hidden"
        animate="visible"
        variants={{
          visible: { transition: { staggerChildren: 0.08 } },
        }}
      >
        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ReportFilters
            filters={filters}
            onFilterChange={handleFilterChange}
            sort={sort}
            onSortChange={handleSortChange}
            total={paginationInfo.total}
          />
        </motion.div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ReportList
            reports={reports}
            pagination={paginationInfo}
            onPageChange={(page) => setPagination((prev) => ({ ...prev, page }))}
            onPerPageChange={(perPage) => setPagination((prev) => ({ ...prev, perPage, page: 1 }))}
            isLoading={isLoading}
            error={error}
            onRetry={refetch}
            viewMode={viewMode}
          />
        </motion.div>
      </motion.div>
    </PageContainer>
  );
};

export default Reports;
