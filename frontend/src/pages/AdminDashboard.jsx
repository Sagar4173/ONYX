import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  UsersIcon,
  FolderIcon,
  ShieldCheckIcon,
  ChartBarIcon,
  ExclamationTriangleIcon,
  CheckCircleIcon,
  BoltIcon,
  ServerIcon,
  CommandLineIcon,
  MagnifyingGlassIcon,
  ArrowPathIcon,
  UserPlusIcon,
  StarIcon,
  FireIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import { MetricCard, Spinner } from "../components/ui/StyleComponents";
import { PageContainer, PageHeader } from "../layouts";
import { adminAPI } from "../services/api";
import { useAuth } from "../components/auth";
import toast from "react-hot-toast";
import HealthScoreRing from "../components/admin/HealthScoreRing";
import ActivityItem from "../components/admin/ActivityItem";
import UserRow from "../components/admin/UserRow";
import ProjectRow from "../components/admin/ProjectRow";
import AdminRoleModal from "../components/admin/AdminRoleModal";
import AdminStatusModal from "../components/admin/AdminStatusModal";

const panelClass = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-6";
const wellInputClass =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] py-2.5 pl-10 pr-4 text-sm text-white placeholder-gray-600 transition-colors focus:border-brass-500/50 focus:outline-none focus:ring-1 focus:ring-brass-500/30";
const iconButtonClass =
  "rounded-onyx border border-gray-800 bg-[#0b0c0d] p-2.5 text-gray-400 transition-colors hover:border-gray-700 hover:text-white";
const tableHeadClass =
  "px-4 py-3 text-left font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";
const tableFooterClass =
  "border-t border-gray-800/70 px-4 py-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";

const severityBars = {
  critical: "#d06f66",
  high: "#d78a4e",
  medium: "#d3a747",
  low: "#719fb4",
  info: "#6d6a61",
};

const AdminDashboard = () => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState("overview");
  const [userSearch, setUserSearch] = useState("");
  const [projectSearch, setProjectSearch] = useState("");
  const [editModal, setEditModal] = useState({ type: null, user: null });

  const isAdmin = user?.role === "admin";

  const { data: stats } = useQuery({
    queryKey: ["admin-dashboard-stats"],
    queryFn: adminAPI.getDashboardStats,
    enabled: isAdmin,
    refetchInterval: 30000,
    staleTime: 30000,
  });

  const { data: usersData, isLoading: usersLoading } = useQuery({
    queryKey: ["admin-users", userSearch],
    queryFn: () => adminAPI.getAllUsers({ search: userSearch, limit: 100 }),
    enabled: isAdmin && activeTab === "users",
    staleTime: 30000,
  });

  const { data: projectsData, isLoading: projectsLoading } = useQuery({
    queryKey: ["admin-projects", projectSearch],
    queryFn: () => adminAPI.getAllProjects({ search: projectSearch, limit: 100 }),
    enabled: isAdmin && activeTab === "projects",
    staleTime: 30000,
  });

  const { data: activityData, isLoading: activityLoading } = useQuery({
    queryKey: ["admin-activity"],
    queryFn: () => adminAPI.getRecentActivity(30),
    enabled: isAdmin,
    staleTime: 30000,
  });

  const deleteUserMutation = useMutation({
    mutationFn: (userId) => adminAPI.deleteUser(userId),
    onSuccess: () => {
      toast.success("User deleted successfully");
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["admin-dashboard-stats"] });
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to delete user");
    },
  });

  const deleteProjectMutation = useMutation({
    mutationFn: (projectId) => adminAPI.deleteProject(projectId),
    onSuccess: () => {
      toast.success("Project deleted successfully");
      queryClient.invalidateQueries({ queryKey: ["admin-projects"] });
      queryClient.invalidateQueries({ queryKey: ["admin-dashboard-stats"] });
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to delete project");
    },
  });

  if (!isAdmin) {
    return (
      <PageContainer>
        <div className="mx-auto mt-16 max-w-2xl rounded-panel border border-gray-800 bg-[#0e1011] p-8 text-center">
          <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-onyx border border-red-500/25 bg-red-500/10">
            <LockClosedIcon className="h-8 w-8 text-red-300" />
          </div>
          <h2 className="font-display text-2xl tracking-tight text-white">Admin Access Required</h2>
          <p className="mt-3 text-sm text-gray-400">
            This area is restricted to administrators only.
          </p>
          <p className="mt-4 text-xs text-gray-500">
            Your current role:{" "}
            <span className="font-mono uppercase tracking-eyebrow text-brass-300">
              {user?.role || "Unknown"}
            </span>
          </p>
        </div>
      </PageContainer>
    );
  }

  const tabs = [
    { id: "overview", label: "Overview", icon: ChartBarIcon },
    { id: "users", label: "Users", icon: UsersIcon },
    { id: "projects", label: "Projects", icon: FolderIcon },
    { id: "activity", label: "Activity", icon: BoltIcon },
  ];

  const renderTabPanel = (key, children) => (
    <motion.div
      key={key}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -12 }}
      className="space-y-6"
    >
      {children}
    </motion.div>
  );

  const refreshButton = (queryKey, label) => (
    <button
      onClick={() => queryClient.invalidateQueries({ queryKey })}
      className={`${iconButtonClass} inline-flex items-center gap-2`}
      title={`Refresh ${label}`}
      aria-label={`Refresh ${label}`}
    >
      <ArrowPathIcon className="h-4 w-4" />
    </button>
  );

  return (
    <PageContainer>
      <div className="mx-auto max-w-7xl">
        <PageHeader
          title="System Administration"
          description={`Complete system control and monitoring · Logged in as ${user?.username}`}
          icon={CommandLineIcon}
          breadcrumb={["Admin"]}
          actions={
            <span className="rounded-onyx border border-brass-500/30 bg-brass-500/10 px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
              Admin
            </span>
          }
        />

        <div className="mb-6 flex w-full gap-1 overflow-x-auto rounded-panel border border-gray-800/80 bg-[#0e1011] p-1.5 sm:w-fit">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`relative flex shrink-0 items-center gap-2 rounded-onyx px-4 py-2 text-sm font-medium transition-colors ${
                activeTab === tab.id
                  ? "text-white"
                  : "text-gray-400 hover:bg-white/[0.02] hover:text-white"
              }`}
            >
              {activeTab === tab.id && (
                <motion.div
                  layoutId="adminTab"
                  className="absolute inset-0 rounded-onyx border border-brass-500/30 bg-brass-500/10"
                />
              )}
              <span className="relative z-10 flex items-center gap-1.5">
                <tab.icon className="h-4 w-4" />
                {tab.label}
              </span>
            </button>
          ))}
        </div>

        <AnimatePresence mode="wait">
          {activeTab === "overview" &&
            renderTabPanel(
              "overview",
              <>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
                  <MetricCard
                    title="Total Users"
                    value={stats?.users?.total || 0}
                    subtitle={`${stats?.users?.active_24h || 0} active today`}
                    icon={UsersIcon}
                    color="blue"
                  />
                  <MetricCard
                    title="Total Projects"
                    value={stats?.projects?.total || 0}
                    subtitle="Across all users"
                    icon={FolderIcon}
                    color="purple"
                  />
                  <MetricCard
                    title="Total Scans"
                    value={stats?.scans?.total || 0}
                    subtitle={`${stats?.scans?.last_24h || 0} in last 24h`}
                    icon={ShieldCheckIcon}
                    color="yellow"
                  />
                  <MetricCard
                    title="Total Findings"
                    value={stats?.scans?.total_findings || 0}
                    subtitle={`${stats?.scans?.findings_by_severity?.critical || 0} critical`}
                    icon={ExclamationTriangleIcon}
                    color={stats?.scans?.findings_by_severity?.critical > 0 ? "red" : "green"}
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <MetricCard
                    title="New Users (7d)"
                    value={stats?.users?.new_7d || 0}
                    subtitle={`${stats?.users?.new_24h || 0} today`}
                    icon={UserPlusIcon}
                    color="green"
                  />
                  <MetricCard
                    title="Admin Users"
                    value={stats?.users?.admin_count || 0}
                    subtitle="System administrators"
                    icon={StarIcon}
                    color="yellow"
                  />
                  <MetricCard
                    title="Scan Success Rate"
                    value={`${stats?.scans?.success_rate || 0}%`}
                    subtitle={`${stats?.scans?.by_status?.completed || 0} completed`}
                    icon={CheckCircleIcon}
                    color="green"
                  />
                </div>

                <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                  <div className={panelClass}>
                    <h3 className="mb-6 flex items-center gap-2 font-display text-lg tracking-tight text-white">
                      <ServerIcon className="h-5 w-5 text-brass-400" />
                      System Health
                    </h3>
                    <div className="mb-6 flex items-center justify-center">
                      <HealthScoreRing score={stats?.system?.health_score || 0} />
                    </div>
                    <div className="space-y-3">
                      <div className="flex items-center justify-between text-sm">
                        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Users by Role
                        </span>
                      </div>
                      {Object.entries(stats?.users?.by_role || {}).map(([role, count]) => (
                        <div key={role} className="flex items-center justify-between">
                          <span className="text-sm capitalize text-gray-400">
                            {role.replace("_", " ")}
                          </span>
                          <span className="font-mono text-sm font-medium text-white">{count}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className={`${panelClass} lg:col-span-2`}>
                    <div className="mb-4 flex items-center justify-between">
                      <h3 className="flex items-center gap-2 font-display text-lg tracking-tight text-white">
                        <BoltIcon className="h-5 w-5 text-brass-400" />
                        Recent Activity
                      </h3>
                      <button
                        onClick={() =>
                          queryClient.invalidateQueries({ queryKey: ["admin-activity"] })
                        }
                        className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-[#0b0c0d] hover:text-white"
                        title="Refresh activity"
                        aria-label="Refresh activity"
                      >
                        <ArrowPathIcon className="h-4 w-4" />
                      </button>
                    </div>
                    <div className="max-h-80 space-y-1 overflow-y-auto">
                      {activityLoading ? (
                        <div className="flex items-center justify-center py-8">
                          <Spinner size="lg" />
                        </div>
                      ) : (
                        activityData?.activities
                          ?.slice(0, 10)
                          .map((activity) => (
                            <ActivityItem
                              key={activity.id || activity.timestamp}
                              activity={activity}
                            />
                          ))
                      )}
                    </div>
                  </div>
                </div>

                <div className={panelClass}>
                  <h3 className="mb-4 flex items-center gap-2 font-display text-lg tracking-tight text-white">
                    <FireIcon className="h-5 w-5 text-red-300" />
                    Findings by Severity (All Projects)
                  </h3>
                  <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
                    {["critical", "high", "medium", "low", "info"].map((severity) => {
                      const count = stats?.scans?.findings_by_severity?.[severity] || 0;
                      const total = stats?.scans?.total_findings || 1;
                      const percentage = Math.round((count / total) * 100) || 0;
                      return (
                        <div key={severity} className="text-center">
                          <div className="mb-2 flex h-24 items-end justify-center">
                            <div
                              className="w-full max-w-[60px] rounded-t-onyx transition-all duration-500"
                              style={{
                                height: `${Math.max(percentage, 5)}%`,
                                backgroundColor: severityBars[severity],
                              }}
                            />
                          </div>
                          <p className="font-display text-2xl leading-none text-white">{count}</p>
                          <p className="mt-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                            {severity}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </>
            )}
        </AnimatePresence>

        <AnimatePresence mode="wait">
          {activeTab === "users" &&
            renderTabPanel(
              "users",
              <>
                <div className="flex items-center gap-4">
                  <div className="relative max-w-md flex-1">
                    <MagnifyingGlassIcon className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-gray-600" />
                    <input
                      type="text"
                      placeholder="Search users by name, email..."
                      value={userSearch}
                      onChange={(e) => setUserSearch(e.target.value)}
                      className={wellInputClass}
                    />
                  </div>
                  {refreshButton(["admin-users"], "users")}
                </div>

                <div className="overflow-x-auto rounded-panel border border-gray-800/80 bg-[#0e1011]">
                  <table className="w-full">
                    <thead className="border-b border-gray-800/80">
                      <tr>
                        {["User", "Role", "Status", "Activity", "Last Login", "Actions"].map(
                          (label) => (
                            <th key={label} className={tableHeadClass}>
                              {label}
                            </th>
                          )
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {usersLoading ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-8 text-center">
                            <Spinner size="lg" />
                          </td>
                        </tr>
                      ) : (
                        usersData?.users?.map((u) => (
                          <UserRow
                            key={u.id}
                            user={u}
                            onEditRole={(u) => setEditModal({ type: "role", user: u })}
                            onEditStatus={(u) => setEditModal({ type: "status", user: u })}
                            onDelete={(u) => {
                              if (
                                confirm(`Are you sure you want to delete user "${u.username}"?`)
                              ) {
                                deleteUserMutation.mutate(u.id);
                              }
                            }}
                          />
                        ))
                      )}
                    </tbody>
                  </table>
                  {usersData?.pagination && (
                    <div className={tableFooterClass}>
                      Showing {usersData.users?.length || 0} of {usersData.pagination.total} users
                    </div>
                  )}
                </div>
              </>
            )}
        </AnimatePresence>

        <AnimatePresence mode="wait">
          {activeTab === "projects" &&
            renderTabPanel(
              "projects",
              <>
                <div className="flex items-center gap-4">
                  <div className="relative max-w-md flex-1">
                    <MagnifyingGlassIcon className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-gray-600" />
                    <input
                      type="text"
                      placeholder="Search projects..."
                      value={projectSearch}
                      onChange={(e) => setProjectSearch(e.target.value)}
                      className={wellInputClass}
                    />
                  </div>
                  {refreshButton(["admin-projects"], "projects")}
                </div>

                <div className="overflow-x-auto rounded-panel border border-gray-800/80 bg-[#0e1011]">
                  <table className="w-full">
                    <thead className="border-b border-gray-800/80">
                      <tr>
                        {["Project", "Owner", "Scans", "Findings", "Created", "Actions"].map(
                          (label) => (
                            <th key={label} className={tableHeadClass}>
                              {label}
                            </th>
                          )
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {projectsLoading ? (
                        <tr>
                          <td colSpan={6} className="px-4 py-8 text-center">
                            <Spinner size="lg" />
                          </td>
                        </tr>
                      ) : (
                        projectsData?.projects?.map((p) => (
                          <ProjectRow
                            key={p.id}
                            project={p}
                            onDelete={(p) => {
                              if (confirm(`Are you sure you want to delete project "${p.name}"?`)) {
                                deleteProjectMutation.mutate(p.id);
                              }
                            }}
                          />
                        ))
                      )}
                    </tbody>
                  </table>
                  {projectsData?.pagination && (
                    <div className={tableFooterClass}>
                      Showing {projectsData.projects?.length || 0} of{" "}
                      {projectsData.pagination.total} projects
                    </div>
                  )}
                </div>
              </>
            )}
        </AnimatePresence>

        <AnimatePresence mode="wait">
          {activeTab === "activity" &&
            renderTabPanel(
              "activity",
              <div className={panelClass}>
                <div className="mb-6 flex items-center justify-between">
                  <h3 className="flex items-center gap-2 font-display text-lg tracking-tight text-white">
                    <BoltIcon className="h-5 w-5 text-brass-400" />
                    System Activity Log
                  </h3>
                  <button
                    onClick={() => queryClient.invalidateQueries({ queryKey: ["admin-activity"] })}
                    className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2 text-sm text-gray-400 transition-colors hover:border-gray-700 hover:text-white"
                  >
                    <ArrowPathIcon className="h-4 w-4" />
                    Refresh
                  </button>
                </div>
                <div className="space-y-1">
                  {activityLoading ? (
                    <div className="flex items-center justify-center py-12">
                      <Spinner size="lg" />
                    </div>
                  ) : (
                    activityData?.activities?.map((activity) => (
                      <ActivityItem key={activity.id || activity.timestamp} activity={activity} />
                    ))
                  )}
                </div>
              </div>
            )}
        </AnimatePresence>

        {editModal.type === "role" && editModal.user && (
          <AdminRoleModal
            user={editModal.user}
            onClose={() => setEditModal({ type: null, user: null })}
          />
        )}
        {editModal.type === "status" && editModal.user && (
          <AdminStatusModal
            user={editModal.user}
            onClose={() => setEditModal({ type: null, user: null })}
          />
        )}
      </div>
    </PageContainer>
  );
};

export default AdminDashboard;
