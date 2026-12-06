/**
 * UIComponents — shared page furniture for ONYX.
 *
 * PageContainer / PageHeader / GlassCard (legacy name, flat stone surface) /
 * SectionHeader / EmptyState / LoadingState / ErrorState / LiveIndicator.
 */
import React from "react";
import { Link } from "react-router-dom";
import {
  HomeIcon,
  FolderIcon,
  DocumentTextIcon,
  ChartBarIcon,
  ShieldCheckIcon,
  CogIcon,
  UsersIcon,
  ClockIcon,
  ArchiveBoxIcon,
  BuildingOfficeIcon,
  ChevronRightIcon,
  BeakerIcon,
} from "@heroicons/react/24/outline";

// eslint-disable-next-line react-refresh/only-export-components
export const pageConfig = {
  "/": {
    title: "Dashboard",
    description: "Security overview and system status",
    icon: HomeIcon,
    breadcrumb: ["Dashboard"],
  },
  "/projects": {
    title: "Projects",
    description: "Manage your security scanning projects",
    icon: FolderIcon,
    breadcrumb: ["Projects"],
  },
  "/reports": {
    title: "Scan Reports",
    description: "View detailed security scan results",
    icon: DocumentTextIcon,
    breadcrumb: ["Reports"],
  },
  "/analytics": {
    title: "Analytics",
    description: "Security trends and insights",
    icon: ChartBarIcon,
    breadcrumb: ["Analytics"],
  },
  "/users": {
    title: "User Management",
    description: "Manage team members and permissions",
    icon: UsersIcon,
    breadcrumb: ["Users"],
  },
  "/audit-logs": {
    title: "Audit Logs",
    description: "Track all system activities and changes",
    icon: ClockIcon,
    breadcrumb: ["Audit Logs"],
  },
  "/retention-policies": {
    title: "Data Retention",
    description: "Configure data lifecycle and retention policies",
    icon: ArchiveBoxIcon,
    breadcrumb: ["Data Retention"],
  },
  "/compliance": {
    title: "Compliance Center",
    description: "Compliance frameworks and assessments",
    icon: BuildingOfficeIcon,
    breadcrumb: ["Compliance"],
  },
  "/settings": {
    title: "Settings",
    description: "Platform configuration and preferences",
    icon: CogIcon,
    breadcrumb: ["Settings"],
  },
  "/admin/ml": {
    title: "ML Dashboard",
    description: "Anomaly detection model status, training, and recent alerts",
    icon: BeakerIcon,
    breadcrumb: ["Admin", "ML Dashboard"],
  },
};

export const Breadcrumb = ({ items = [] }) => {
  if (items.length === 0) return null;

  return (
    <nav className="flex items-center gap-2 text-xs mb-5" aria-label="Breadcrumb">
      <Link
        to="/"
        className="text-gray-500 hover:text-gray-200 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 rounded-sm"
        aria-label="Home"
      >
        <HomeIcon className="h-3.5 w-3.5" />
      </Link>
      {items.map((item, index) => (
        <React.Fragment key={index}>
          <ChevronRightIcon className="h-3 w-3 text-gray-700" aria-hidden="true" />
          <span
            className={
              index === items.length - 1
                ? "text-gray-300 font-medium"
                : "text-gray-500 uppercase tracking-eyebrow text-[10px]"
            }
            aria-current={index === items.length - 1 ? "page" : undefined}
          >
            {item}
          </span>
        </React.Fragment>
      ))}
    </nav>
  );
};

export const PageHeader = ({ title, description, icon: Icon, actions, breadcrumb = [] }) => {
  return (
    <header className="mb-8 lg:mb-10">
      <Breadcrumb items={breadcrumb} />
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex items-start gap-4 min-w-0">
          {Icon && (
            <span className="mt-1 hidden sm:flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-onyx border border-gray-800 text-brass-400">
              <Icon className="h-[18px] w-[18px]" aria-hidden="true" />
            </span>
          )}
          <div className="min-w-0">
            <h1 className="font-display text-[2rem] leading-[1.05] tracking-tight text-white sm:text-[2.6rem]">
              {title}
            </h1>
            {description && (
              <p className="mt-2 max-w-2xl text-sm leading-relaxed text-gray-400">{description}</p>
            )}
          </div>
        </div>
        {actions && (
          <div className="flex flex-wrap items-center gap-3 sm:justify-end">{actions}</div>
        )}
      </div>
      <div className="onyx-rule mt-6" />
    </header>
  );
};

export const PageContainer = ({ children, className = "" }) => (
  <div className={`mx-auto w-full max-w-[1480px] px-4 py-6 sm:px-6 lg:px-9 lg:py-9 ${className}`}>
    {children}
  </div>
);

/**
 * Legacy name retained for compatibility. Renders a flat stone panel with a
 * hairline border — no glass, blur, or decorative glow.
 */
export const GlassCard = ({ children, className = "", noPadding = false }) => (
  <section className={`onyx-card ${noPadding ? "" : "p-5 sm:p-6"} ${className}`}>
    {children}
  </section>
);

export const SectionHeader = ({ title, description, action }) => (
  <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
    <div>
      <h2 className="text-[15px] font-semibold tracking-tight text-white">{title}</h2>
      {description && <p className="mt-1 text-xs leading-relaxed text-gray-500">{description}</p>}
    </div>
    {action}
  </div>
);

export const EmptyState = ({ icon: Icon, title, description, action }) => (
  <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
    {Icon && (
      <span className="mb-5 flex h-12 w-12 items-center justify-center rounded-full border border-gray-800 bg-gray-900/60">
        <Icon className="h-5 w-5 text-gray-500" aria-hidden="true" />
      </span>
    )}
    <h3 className="text-sm font-semibold text-gray-200">{title}</h3>
    {description && (
      <p className="mt-1.5 max-w-sm text-xs leading-relaxed text-gray-500">{description}</p>
    )}
    {action && <div className="mt-5">{action}</div>}
  </div>
);

export const SkeletonCard = ({ className = "", lines = 3 }) => (
  <div className={`skeleton-card p-5 ${className}`}>
    <div className="mb-5 flex items-center justify-between">
      <div className="skeleton h-8 w-8 rounded-md" />
      <div className="skeleton h-4 w-14 rounded-sm" />
    </div>
    <div className="skeleton mb-2 h-7 w-24 rounded-sm" />
    <div className="skeleton mb-1 h-3 w-32 rounded-sm" />
    {lines > 2 && <div className="skeleton mt-2 h-2.5 w-20 rounded-sm" />}
  </div>
);

export const LoadingState = ({ message = "Loading…", cards = 4 }) => (
  <div>
    <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: cards }).map((_, i) => (
        <SkeletonCard key={i} />
      ))}
    </div>
    <div className="flex items-center justify-center gap-3 py-6">
      <div className="loading-spinner" />
      <p className="text-xs uppercase tracking-eyebrow text-gray-500">{message}</p>
    </div>
  </div>
);

export const LiveIndicator = ({ status = "connected", label }) => {
  const config = {
    connected: { color: "bg-emerald-500", text: "text-emerald-400", label: label || "Live" },
    scanning: { color: "bg-brass-400", text: "text-brass-300", label: label || "Scanning" },
    disconnected: { color: "bg-red-500", text: "text-red-400", label: label || "Offline" },
    idle: { color: "bg-gray-600", text: "text-gray-400", label: label || "Idle" },
  };
  const c = config[status] || config.idle;

  return (
    <div className="flex items-center gap-2">
      <span className={`relative flex h-1.5 w-1.5`}>
        {status === "connected" && (
          <span
            className={`absolute inline-flex h-full w-full animate-ping rounded-full ${c.color} opacity-40`}
          />
        )}
        <span className={`relative inline-flex h-1.5 w-1.5 rounded-full ${c.color}`} />
      </span>
      <span className={`text-[10px] font-medium uppercase tracking-eyebrow ${c.text}`}>
        {c.label}
      </span>
    </div>
  );
};

export const ErrorState = ({ title = "Something went wrong", message, onRetry }) => (
  <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
    <span className="mb-5 flex h-12 w-12 items-center justify-center rounded-full border border-red-900/60 bg-red-950/30">
      <ShieldCheckIcon className="h-5 w-5 text-red-400" aria-hidden="true" />
    </span>
    <h3 className="text-sm font-semibold text-gray-200">{title}</h3>
    <p className="mt-1.5 max-w-sm text-xs leading-relaxed text-gray-500">{message}</p>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="mt-5 inline-flex items-center gap-2 rounded-onyx border border-gray-700 px-4 py-2 text-xs font-medium text-gray-200 transition-colors hover:border-brass-400/50 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
      >
        Try again
      </button>
    )}
  </div>
);

export default {
  PageContainer,
  PageHeader,
  Breadcrumb,
  GlassCard,
  SectionHeader,
  EmptyState,
  SkeletonCard,
  LoadingState,
  LiveIndicator,
  ErrorState,
  pageConfig,
};
