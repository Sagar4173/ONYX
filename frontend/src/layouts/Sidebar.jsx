/**
 * Sidebar — ONYX application navigation.
 *
 * A calm stone column: grouped destinations, hairline rules, one brass marker
 * for the current page. No gradients, glass, or per-item colors.
 */
import { useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { NavLink, useLocation } from "react-router-dom";
import {
  XMarkIcon,
  Bars3Icon,
  ChevronLeftIcon,
  ChevronRightIcon,
  HomeIcon,
  FolderIcon,
  DocumentChartBarIcon,
  ChartBarIcon,
  ShieldCheckIcon,
  ShieldExclamationIcon,
  UsersIcon,
  Cog6ToothIcon,
  ClipboardDocumentListIcon,
  ClockIcon,
  CpuChipIcon,
  BeakerIcon,
  RocketLaunchIcon,
} from "@heroicons/react/24/outline";
import { OnyxLogo } from "../components/common";
import { useAuth } from "../components/auth";

const getNavigation = (user) => {
  const workspace = [
    { name: "Dashboard", path: "/dashboard", icon: HomeIcon },
    { name: "Projects", path: "/projects", icon: FolderIcon },
    { name: "Reports", path: "/reports", icon: DocumentChartBarIcon },
    { name: "Analytics", path: "/analytics", icon: ChartBarIcon },
  ];

  const assurance = [
    { name: "Compliance", path: "/compliance", icon: ShieldCheckIcon },
    { name: "Scheduled Scans", path: "/scheduled-scans", icon: ClockIcon },
    { name: "Secret History", path: "/secret-history", icon: ShieldExclamationIcon },
  ];

  const administration = [
    { name: "Admin Panel", path: "/admin", icon: CpuChipIcon },
    { name: "Users", path: "/users", icon: UsersIcon },
    { name: "Audit Logs", path: "/audit-logs", icon: ClipboardDocumentListIcon },
    { name: "Data Retention", path: "/retention-policies", icon: ClockIcon },
    { name: "ML Dashboard", path: "/admin/ml", icon: BeakerIcon },
  ];

  const system = [
    { name: "Onboarding", path: "/onboarding", icon: RocketLaunchIcon },
    { name: "Settings", path: "/settings", icon: Cog6ToothIcon },
  ];

  const isAdmin = user?.role === "admin" || user?.role === "ADMIN";

  return [
    { label: "Workspace", items: workspace },
    { label: "Assurance", items: assurance },
    ...(isAdmin ? [{ label: "Administration", items: administration }] : []),
    { label: "System", items: system },
  ];
};

const NavItem = ({ item, collapsed, onClick, paths = [] }) => {
  const location = useLocation();
  const hasMoreSpecificItem = paths.some(
    (path) =>
      path !== item.path &&
      path.startsWith(item.path + "/") &&
      (location.pathname === path || location.pathname.startsWith(path + "/"))
  );
  const isActive =
    location.pathname === item.path ||
    (item.path !== "/dashboard" &&
      !hasMoreSpecificItem &&
      location.pathname.startsWith(item.path + "/"));
  const Icon = item.icon;

  return (
    <NavLink
      to={item.path}
      onClick={onClick}
      title={collapsed ? item.name : undefined}
      aria-current={isActive ? "page" : null}
      className={`group relative flex min-h-[38px] items-center gap-3 rounded-onyx px-3 py-2 text-[13px] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 ${
        isActive
          ? "bg-white/[0.055] text-white"
          : "text-gray-400 hover:bg-white/[0.035] hover:text-gray-100"
      } ${collapsed ? "justify-center px-0" : ""}`}
    >
      {isActive && !collapsed && (
        <span
          className="absolute left-0 top-1/2 h-4 w-[2px] -translate-y-1/2 rounded-r bg-brass-400"
          aria-hidden="true"
        />
      )}
      <Icon
        className={`h-[18px] w-[18px] flex-shrink-0 ${
          isActive ? "text-brass-300" : "text-gray-500 group-hover:text-gray-300"
        }`}
        aria-hidden="true"
      />
      {!collapsed && <span className="truncate">{item.name}</span>}
    </NavLink>
  );
};

const Logo = ({ collapsed }) => (
  <div className={`flex items-center gap-3 ${collapsed ? "justify-center" : ""}`}>
    <OnyxLogo className="h-8 w-8 flex-shrink-0" />
    {!collapsed && (
      <div className="min-w-0">
        <p className="font-display text-xl leading-none tracking-wide text-white">ONYX</p>
        <p className="mt-1 font-mono text-[9px] uppercase tracking-[0.2em] text-gray-500">
          Security Intelligence
        </p>
      </div>
    )}
  </div>
);

const Navigation = ({ collapsed, onNavigate }) => {
  const { user } = useAuth();
  const groups = getNavigation(user);
  const paths = groups.flatMap((group) => group.items.map((item) => item.path));

  return (
    <nav className="flex flex-1 flex-col overflow-y-auto px-3 py-5" aria-label="Primary">
      {groups.map((group, groupIndex) => (
        <div key={group.label} className={groupIndex > 0 ? "mt-6" : ""}>
          {!collapsed && (
            <p className="mb-2 px-3 font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
              {group.label}
            </p>
          )}
          {collapsed && groupIndex > 0 && <div className="mx-2 mb-3 border-t border-gray-800" />}
          <div className="space-y-0.5">
            {group.items.map((item) => (
              <NavItem
                key={item.path}
                item={item}
                collapsed={collapsed}
                onClick={onNavigate}
                paths={paths}
              />
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
};

const DesktopSidebar = ({ collapsed, onToggle }) => (
  <aside
    className={`fixed left-0 top-0 z-40 hidden h-screen flex-col border-r border-gray-800/80 bg-[#0d0e0f] transition-[width] duration-200 lg:flex ${
      collapsed ? "w-[76px]" : "w-[256px]"
    }`}
  >
    <div
      className={`flex h-[68px] flex-shrink-0 items-center border-b border-gray-800/80 ${
        collapsed ? "justify-center px-4" : "px-5"
      }`}
    >
      <Logo collapsed={collapsed} />
    </div>

    <Navigation collapsed={collapsed} />

    <div className="flex-shrink-0 border-t border-gray-800/80 p-3">
      {!collapsed ? (
        <>
          <div className="mb-3 flex items-center justify-between px-2">
            <span className="flex items-center gap-2 text-[11px] text-gray-500">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
              Systems nominal
            </span>
            <span className="font-mono text-[10px] text-gray-700">v1.0.0</span>
          </div>
          <button
            onClick={onToggle}
            aria-label="Collapse sidebar"
            aria-expanded={!collapsed}
            className="flex w-full items-center gap-2 rounded-onyx px-2 py-2 text-[11px] text-gray-500 transition-colors hover:bg-white/[0.035] hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          >
            <ChevronLeftIcon className="h-4 w-4" aria-hidden="true" />
            Collapse
          </button>
        </>
      ) : (
        <button
          onClick={onToggle}
          aria-label="Expand sidebar"
          aria-expanded={!collapsed}
          className="flex w-full items-center justify-center rounded-onyx py-2 text-gray-500 transition-colors hover:bg-white/[0.035] hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          <ChevronRightIcon className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </div>
  </aside>
);

const MobileSidebar = ({ isOpen, onClose }) => {
  useEffect(() => {
    const handleEscape = (e) => {
      if (e.key === "Escape") onClose();
    };
    if (isOpen) {
      document.addEventListener("keydown", handleEscape);
      document.body.style.overflow = "hidden";
    }
    return () => {
      document.removeEventListener("keydown", handleEscape);
      document.body.style.overflow = "";
    };
  }, [isOpen, onClose]);

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-50 lg:hidden"
        >
          <div className="fixed inset-0 bg-black/70" onClick={onClose} aria-hidden="true" />
          <motion.aside
            initial={{ x: -280 }}
            animate={{ x: 0 }}
            exit={{ x: -280 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="fixed left-0 top-0 flex h-full w-[272px] flex-col border-r border-gray-800 bg-[#0d0e0f]"
            aria-label="Mobile navigation"
          >
            <div className="flex h-[68px] flex-shrink-0 items-center justify-between border-b border-gray-800 px-5">
              <Logo collapsed={false} />
              <button
                onClick={onClose}
                aria-label="Close navigation menu"
                className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                <XMarkIcon className="h-5 w-5" />
              </button>
            </div>

            <Navigation collapsed={false} onNavigate={onClose} />

            <div className="flex-shrink-0 border-t border-gray-800 p-4">
              <p className="flex items-center gap-2 text-[11px] text-gray-500">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
                Systems nominal
              </p>
            </div>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export const MobileMenuButton = ({ onClick }) => (
  <button
    onClick={onClick}
    aria-label="Open navigation menu"
    className="rounded-onyx border border-gray-800 p-2 text-gray-400 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 lg:hidden"
  >
    <Bars3Icon className="h-5 w-5" />
  </button>
);

export default function Sidebar({ collapsed, onToggle, mobileOpen, onMobileClose }) {
  return (
    <>
      <DesktopSidebar collapsed={collapsed} onToggle={onToggle} />
      <MobileSidebar isOpen={mobileOpen} onClose={onMobileClose} />
    </>
  );
}
