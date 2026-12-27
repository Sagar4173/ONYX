import { motion } from "framer-motion";
import { useState, useCallback, useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { PlusIcon } from "@heroicons/react/24/outline";
import { toast } from "@/lib/toast";
import { Button } from "../ui/StyleComponents";
import { PageContainer, PageHeader } from "../../layouts/UIComponents";
import { projectsAPI } from "../../services/api";
import { UsersIcon } from "@heroicons/react/24/outline";
import ProjectStatsBar from "./ProjectStatsBar";
import ProjectFilters from "./ProjectFilters";
import ProjectGrid from "./ProjectGrid";
import DeleteProjectModal from "./DeleteProjectModal";

const ProjectManagement = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();

  // Quick actions link to /projects?action=new; send them to the setup page.
  useEffect(() => {
    if (searchParams.get("action") === "new") {
      navigate("/projects/new", { replace: true });
    }
  }, [navigate, searchParams]);

  // View state
  const [viewMode, setViewMode] = useState("grid");

  // Filter + sort state
  const [filters, setFilters] = useState({ search: "", status: "", category: "", priority: "" });
  const [sort, setSort] = useState({ field: "name" });

  // Pagination state
  const [pagination, setPagination] = useState({ page: 1, perPage: 24 });

  // Selection
  const [selectedIds, setSelectedIds] = useState(new Set());

  // Modal state
  const [deletingProject, setDeletingProject] = useState(null);
  const [deleteConfirmText, setDeleteConfirmText] = useState("");

  // Data
  const {
    data: projectsData,
    isLoading,
    isFetching,
    error,
    refetch,
  } = useQuery({
    queryKey: ["projects", filters, sort, pagination],
    queryFn: () =>
      projectsAPI
        .getProjects({
          ...filters,
          sort_by: sort.field,
          page: pagination.page,
          per_page: pagination.perPage,
        })
        .then((res) => res.data || res),
  });

  const { data: analytics, isLoading: analyticsLoading } = useQuery({
    queryKey: ["projectAnalytics"],
    queryFn: () => projectsAPI.getAnalyticsOverview().then((res) => res.data || res),
  });

  const { data: templates } = useQuery({
    queryKey: ["projectTemplates"],
    queryFn: projectsAPI.getTemplateCategories,
  });

  // Mutations
  const deleteMutation = useMutation({
    mutationFn: (id) => projectsAPI.deleteProject(id),
    onSuccess: () => {
      toast.success("Project deleted");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      queryClient.invalidateQueries({ queryKey: ["recent-reports"] });
      setDeletingProject(null);
      setDeleteConfirmText("");
    },
    onError: (err) => toast.error(err.message || "Failed to delete project"),
  });

  const bulkArchiveMutation = useMutation({
    mutationFn: (ids) =>
      Promise.all(ids.map((id) => projectsAPI.updateProject(id, { status: "archived" }))),
    onSuccess: () => {
      toast.success("Projects archived");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
      setSelectedIds(new Set());
    },
    onError: (err) => toast.error(err.message || "Failed to archive projects"),
  });

  const projects = projectsData?.projects ?? projectsData ?? [];
  const paginationInfo = projectsData?.pagination || {
    page: 1,
    perPage: 24,
    total: projects.length,
    totalPages: 1,
    has_more: false,
  };

  const handleView = useCallback(
    (project) => {
      if (project?.action === "create") {
        navigate("/projects/new");
        return;
      }
      if (project?.id) navigate(`/project/${project.id}`);
    },
    [navigate]
  );

  const handleEdit = useCallback(
    (project) => {
      if (project?.id) navigate(`/project/${project.id}?tab=settings`);
    },
    [navigate]
  );
  const handleDelete = (project) => setDeletingProject(project);

  const handleFilterChange = (next) => {
    setFilters(next);
    setPagination((prev) => ({ ...prev, page: 1 }));
    setSelectedIds(new Set());
  };

  const handleSortChange = (next) => {
    setSort(next);
    setPagination((prev) => ({ ...prev, page: 1 }));
  };

  const handleBulkDelete = (ids) => {
    if (window.confirm(`Delete ${ids.size} selected projects?`)) {
      Promise.all([...ids].map((id) => projectsAPI.deleteProject(id)))
        .then(() => {
          toast.success(`Deleted ${ids.size} projects`);
          queryClient.invalidateQueries({ queryKey: ["projects"] });
          queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
          queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
          queryClient.invalidateQueries({ queryKey: ["recent-reports"] });
          setSelectedIds(new Set());
        })
        .catch((err) => toast.error(err.message || "Failed to delete projects"));
    }
  };

  return (
    <PageContainer>
      <PageHeader
        title="Projects"
        description="Manage your security scanning projects"
        icon={UsersIcon}
        breadcrumb={["Projects"]}
        actions={
          <Button
            variant="primary"
            leftIcon={<PlusIcon className="w-5 h-5" />}
            onClick={() => navigate("/projects/new")}
          >
            New Project
          </Button>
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
          <ProjectStatsBar analytics={analytics} isLoading={analyticsLoading} />
        </motion.div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ProjectFilters
            filters={filters}
            onFilterChange={handleFilterChange}
            sort={sort}
            onSortChange={handleSortChange}
            viewMode={viewMode}
            onViewModeChange={setViewMode}
            categories={templates?.categories}
            priorities={templates?.priorities}
            total={paginationInfo.total}
          />
        </motion.div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <ProjectGrid
            projects={projects}
            viewMode={viewMode}
            pagination={paginationInfo}
            onPageChange={(page) => setPagination((prev) => ({ ...prev, page }))}
            onPerPageChange={(perPage) => setPagination((prev) => ({ ...prev, perPage, page: 1 }))}
            selectedIds={selectedIds}
            onSelectionChange={setSelectedIds}
            onView={handleView}
            onEdit={handleEdit}
            onDelete={handleDelete}
            onBulkArchive={(ids) => bulkArchiveMutation.mutate([...ids])}
            onBulkDelete={handleBulkDelete}
            isLoading={isLoading}
            isFetching={isFetching}
            error={error}
            onRetry={refetch}
          />
        </motion.div>
      </motion.div>

      <DeleteProjectModal
        isOpen={!!deletingProject}
        onClose={() => {
          setDeletingProject(null);
          setDeleteConfirmText("");
        }}
        projectName={deletingProject?.name || ""}
        totalScans={
          deletingProject?.total_scans ??
          deletingProject?.stats?.total_scans ??
          deletingProject?.scan_count ??
          0
        }
        deleteConfirmText={deleteConfirmText}
        setDeleteConfirmText={setDeleteConfirmText}
        onConfirm={() => {
          if (deletingProject?.id) deleteMutation.mutate(deletingProject.id);
        }}
        isPending={deleteMutation.isPending}
      />
    </PageContainer>
  );
};

export default ProjectManagement;
