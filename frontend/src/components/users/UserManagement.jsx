import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  UsersIcon,
  ShieldCheckIcon,
  ChartBarIcon,
  Cog6ToothIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import api from "../../services/api";
import { useAuth } from "../auth";
import { PageContainer, PageHeader } from "../../layouts";
import ParticleBackground from "../projects/ParticleBackground";
import UserFilters from "./UserFilters";
import UserTable from "./UserTable";
import UserModal from "./UserModal";
import UserStatsTab from "./UserStatsTab";
import UserSecurityTab from "./UserSecurityTab";
import UserSettingsTab from "./UserSettingsTab";

const TABS = [
  { key: "users", label: "Users", icon: UsersIcon },
  { key: "statistics", label: "Statistics", icon: ChartBarIcon },
  { key: "security", label: "Security", icon: ShieldCheckIcon },
  { key: "settings", label: "Settings", icon: Cog6ToothIcon },
];

const contentAnim = { hidden: { opacity: 0, x: 8 }, show: { opacity: 1, x: 0 } };

const FallbackPanel = ({ icon: Icon, title, children, tone = "red" }) => (
  <div className="min-h-screen bg-[#0b0c0d] p-4 sm:p-6 lg:p-8">
    <div className="mx-auto max-w-7xl">
      <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-8 text-center">
        <div
          className={`mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-onyx border ${
            tone === "orange"
              ? "border-orange-500/20 bg-orange-500/[0.06]"
              : "border-red-500/20 bg-red-500/[0.06]"
          }`}
        >
          <Icon className={`h-8 w-8 ${tone === "orange" ? "text-orange-300" : "text-red-300"}`} />
        </div>
        <h2 className="mb-2 text-2xl font-semibold text-white">{title}</h2>
        {children}
      </div>
    </div>
  </div>
);

const UserManagement = () => {
  const { user, isAuthenticated } = useAuth();
  const [selectedTab, setSelectedTab] = useState("users");
  const [selectedUsers, setSelectedUsers] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [filters, setFilters] = useState({
    role: "",
    status: "",
    sortBy: "created_at",
    sortOrder: "desc",
  });
  const [showUserModal, setShowUserModal] = useState(false);
  const [selectedUser, setSelectedUser] = useState(null);

  const hasAdminAccess = user?.role === "admin" || user?.role === "security_manager";

  const {
    data: usersData,
    isLoading: usersLoading,
    error: usersError,
  } = useQuery({
    queryKey: ["users", searchQuery, filters],
    queryFn: async () => {
      const params = new URLSearchParams({
        search: searchQuery,
        role: filters.role,
        status: filters.status,
        sort_by: filters.sortBy,
        sort_order: filters.sortOrder,
        limit: "50",
      });
      const response = await api.get(`/users?${params}`);
      return response.data;
    },
    enabled: isAuthenticated && hasAdminAccess,
    retry: false,
  });

  const { data: statistics, isLoading: statsLoading } = useQuery({
    queryKey: ["userStatistics"],
    queryFn: async () => {
      const response = await api.get("/users/statistics");
      return response.data;
    },
    enabled: isAuthenticated && hasAdminAccess,
    retry: false,
  });

  const { data: securityOverview, isLoading: securityLoading } = useQuery({
    queryKey: ["securityOverview"],
    queryFn: async () => {
      const response = await api.get("/users/security/overview");
      return response.data;
    },
    enabled: isAuthenticated && hasAdminAccess,
    retry: false,
  });

  const handleUserSelect = (userId) => {
    setSelectedUsers((prev) =>
      prev.includes(userId) ? prev.filter((id) => id !== userId) : [...prev, userId]
    );
  };

  const handleSelectAll = () => {
    if (selectedUsers.length === usersData?.users?.length) {
      setSelectedUsers([]);
    } else {
      setSelectedUsers(usersData?.users?.map((user) => user.id) || []);
    }
  };

  if (!isAuthenticated) {
    return (
      <FallbackPanel icon={ExclamationTriangleIcon} title="Authentication Required">
        <p className="text-sm text-gray-400">Please log in to access the user management system.</p>
      </FallbackPanel>
    );
  }

  if (!hasAdminAccess) {
    return (
      <FallbackPanel icon={LockClosedIcon} title="Access Denied" tone="orange">
        <p className="mx-auto mb-4 max-w-xl text-sm text-gray-400">
          You need administrator or security manager privileges to access the user management
          system.
        </p>
        <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Current role: <span className="text-brass-200">{user?.role || "Unknown"}</span>
        </p>
      </FallbackPanel>
    );
  }

  return (
    <div className="relative min-h-screen">
      <ParticleBackground />
      <PageContainer>
        <div className="relative z-10 mx-auto max-w-7xl">
          <PageHeader
            title="User Management"
            description="Manage users, roles, and security settings"
            icon={UsersIcon}
            breadcrumb={["Users"]}
          />

          <div className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-1">
            <nav className="flex space-x-1">
              {TABS.map((tab) => {
                const Icon = tab.icon;
                const active = selectedTab === tab.key;
                return (
                  <button
                    key={tab.key}
                    onClick={() => setSelectedTab(tab.key)}
                    className={`relative flex items-center space-x-2 rounded-onyx px-4 py-2.5 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] ${
                      active ? "text-brass-100" : "text-gray-400 hover:text-gray-200"
                    }`}
                  >
                    {active && (
                      <motion.div
                        layoutId="user-tab"
                        className="absolute inset-0 rounded-onyx border border-brass-500/30 bg-brass-500/[0.08]"
                        initial={false}
                        transition={{ type: "spring", stiffness: 500, damping: 30 }}
                      />
                    )}
                    <span className="relative z-10 flex items-center space-x-2">
                      <Icon className="h-4 w-4" />
                      <span>{tab.label}</span>
                    </span>
                  </button>
                );
              })}
            </nav>
          </div>

          <motion.div
            key={selectedTab}
            variants={contentAnim}
            initial="hidden"
            animate="show"
            transition={{ duration: 0.2 }}
          >
            {selectedTab === "users" && (
              <div className="space-y-6">
                <UserFilters
                  searchQuery={searchQuery}
                  setSearchQuery={setSearchQuery}
                  filters={filters}
                  setFilters={setFilters}
                  selectedUsers={selectedUsers}
                  setSelectedUsers={setSelectedUsers}
                />
                <UserTable
                  usersData={usersData}
                  usersLoading={usersLoading}
                  usersError={usersError}
                  selectedUsers={selectedUsers}
                  onSelectAll={handleSelectAll}
                  onSelectUser={handleUserSelect}
                  onViewUser={(user) => {
                    setSelectedUser(user);
                    setShowUserModal(true);
                  }}
                />
              </div>
            )}
            {selectedTab === "statistics" && (
              <UserStatsTab statistics={statistics} statsLoading={statsLoading} />
            )}
            {selectedTab === "security" && (
              <UserSecurityTab
                securityOverview={securityOverview}
                securityLoading={securityLoading}
              />
            )}
            {selectedTab === "settings" && <UserSettingsTab />}
          </motion.div>

          <UserModal
            user={selectedUser}
            isOpen={showUserModal}
            onClose={() => {
              setShowUserModal(false);
              setSelectedUser(null);
            }}
          />
        </div>
      </PageContainer>
    </div>
  );
};

export default UserManagement;
