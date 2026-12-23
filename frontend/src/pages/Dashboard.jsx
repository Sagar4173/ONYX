import { useMemo } from "react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ShieldCheckIcon,
  BoltIcon,
  PlusIcon,
  ArrowPathIcon,
  ArrowRightIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import { reportsAPI } from "../services/api";
import { dashboardAPI } from "../services/dashboardService";
import { PageContainer, PageHeader, GlassCard, SectionHeader, EmptyState } from "../layouts";
import MetricCard from "../components/projects/MetricCard";
import DashboardHero from "../components/dashboard/DashboardHero";
import ScoreTrendChart from "../components/dashboard/ScoreTrendChart";
import QuickActions from "../components/dashboard/QuickActions";
import RecentScans from "../components/dashboard/RecentScans";

const SEVERITIES = [
  { key: "critical", label: "Critical", color: "#d06f66" },
  { key: "high", label: "High", color: "#d98a52" },
  { key: "medium", label: "Medium", color: "#d3a747" },
  { key: "low", label: "Low", color: "#719fb4" },
];

const Dashboard = ({ notifications = [] }) => {
  const {
    data: stats,
    isLoading: statsLoading,
    refetch: refetchStats,
    isFetching: statsFetching,
  } = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: () => dashboardAPI.getQuickStats(),
    refetchInterval: 30000,
    staleTime: 30000,
  });

  const {
    data: reportsData,
    isLoading: reportsLoading,
    error: reportsError,
    refetch: refetchReports,
  } = useQuery({
    queryKey: ["recent-reports"],
    queryFn: () => reportsAPI.getReports({ limit: 10, sort_by: "created_at", sort_order: "desc" }),
    staleTime: 30000,
  });

  const { recentReports, severityDistribution } = useMemo(() => {
    const reports = reportsData?.reports || reportsData?.data || [];
    const dist = reports.reduce(
      (acc, r) => {
        const sev = r.findings_by_severity || {};
        acc.critical += sev.critical || 0;
        acc.high += sev.high || 0;
        acc.medium += sev.medium || 0;
        acc.low += sev.low || 0;
        return acc;
      },
      { critical: 0, high: 0, medium: 0, low: 0 }
    );
    return { recentReports: reports, severityDistribution: dist };
  }, [reportsData]);

  const score = stats?.avgSecurityScore != null ? Math.round(stats.avgSecurityScore) : null;
  const scoreTrend = stats?.scoreTrend ?? null;
  const severityMax = Math.max(...SEVERITIES.map((s) => severityDistribution[s.key] || 0), 1);

  const refresh = () => {
    refetchStats();
    refetchReports();
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.25 }}
      className="relative min-h-screen"
    >
      <PageContainer>
        <PageHeader
          title="Security posture"
          description="A live read on exposure, evidence, and the work in front of your team."
          icon={ShieldCheckIcon}
          breadcrumb={["Dashboard"]}
          actions={
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={refresh}
                className="inline-flex items-center justify-center gap-2 rounded-onyx border border-gray-800 px-3.5 py-2 text-xs font-medium text-gray-400 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                <ArrowPathIcon
                  className={`h-3.5 w-3.5 ${statsFetching ? "animate-spin" : ""}`}
                  aria-hidden="true"
                />
                Refresh
              </button>
              <Link
                to="/projects?action=new"
                className="inline-flex items-center justify-center gap-2 rounded-onyx bg-white px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-950"
              >
                <PlusIcon className="h-4 w-4" aria-hidden="true" />
                New project
              </Link>
            </div>
          }
        />

        <DashboardHero securityScore={score} scoreTrend={scoreTrend} />

        {statsLoading ? (
          <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="onyx-card flex h-[116px] flex-col justify-between p-5">
                <div className="skeleton h-7 w-7 rounded-md" />
                <div>
                  <div className="skeleton mb-2 h-8 w-16" />
                  <div className="skeleton h-2.5 w-24" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
            <MetricCard
              label="Projects"
              value={stats?.totalProjects ?? 0}
              trend={stats?.projectsTrend}
              icon={ShieldCheckIcon}
              color="#d3a747"
            />
            <MetricCard
              label="Total scans"
              value={stats?.totalScans ?? 0}
              trend={stats?.scansTrend}
              icon={ArrowPathIcon}
              color="#719fb4"
            />
            <MetricCard
              label="Open issues"
              value={stats?.openIssues ?? 0}
              trend={stats?.issuesTrend}
              icon={BoltIcon}
              color={stats?.openIssues > 0 ? "#d06f66" : "#5daf78"}
            />
            <MetricCard
              label="Average score"
              value={score != null ? score : "—"}
              trend={scoreTrend}
              icon={ShieldCheckIcon}
              color={
                score == null
                  ? "#74716a"
                  : score >= 80
                    ? "#5daf78"
                    : score >= 60
                      ? "#d3a747"
                      : "#d06f66"
              }
            />
          </div>
        )}

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <GlassCard className="lg:col-span-2">
            <SectionHeader
              title="Score trend"
              description="Completed scans, in chronological order"
            />
            <ScoreTrendChart reports={recentReports} />

            <div className="mt-6 border-t border-gray-800/70 pt-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
                  Vulnerability distribution
                </h3>
                <span className="font-mono text-[10px] text-gray-600">latest reports</span>
              </div>
              <div className="space-y-3">
                {SEVERITIES.map(({ key, label, color }) => {
                  const count = severityDistribution[key] || 0;
                  const width = Math.max((count / severityMax) * 100, count > 0 ? 2 : 0);
                  return (
                    <div key={key} className="flex items-center gap-4">
                      <span className="w-16 flex-shrink-0 text-[11px] text-gray-400">{label}</span>
                      <span className="h-1 flex-1 overflow-hidden rounded-full bg-gray-800/80">
                        <span
                          className="block h-full rounded-full"
                          style={{ width: `${width}%`, backgroundColor: color }}
                        />
                      </span>
                      <span className="w-8 flex-shrink-0 text-right font-mono text-[11px] tabular text-gray-300">
                        {count}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          </GlassCard>

          <GlassCard>
            <SectionHeader title="Quick actions" description="Common operations" />
            <QuickActions />
          </GlassCard>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <GlassCard>
            <div className="mb-2 flex items-start justify-between gap-4">
              <SectionHeader
                title="Recent scans"
                description="Latest completed and running scans"
              />
              <Link
                to="/reports"
                className="mt-0.5 flex flex-shrink-0 items-center gap-1 text-[11px] text-gray-500 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                All reports
                <ArrowRightIcon className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
            <RecentScans
              scans={recentReports}
              isLoading={reportsLoading}
              error={reportsError}
              onRetry={refetchReports}
            />
          </GlassCard>

          <GlassCard>
            <SectionHeader
              title="Live activity"
              description="Real-time notifications and updates"
            />
            <div className="max-h-[280px] space-y-px overflow-y-auto">
              {notifications.length === 0 ? (
                <EmptyState
                  icon={BoltIcon}
                  title="No recent activity"
                  description="Updates will appear here in real-time"
                />
              ) : (
                notifications.slice(0, 6).map((notif) => {
                  const tone =
                    notif.type === "scan_completed"
                      ? "text-emerald-400"
                      : notif.type === "scan_partial"
                        ? "text-amber-300"
                        : notif.type === "scan_error"
                          ? "text-red-400"
                          : notif.type === "scan_started"
                            ? "text-brass-300"
                            : "text-gray-400";
                  const IconComponent =
                    notif.type === "scan_completed"
                      ? ShieldCheckIcon
                      : notif.type === "scan_partial"
                        ? ExclamationTriangleIcon
                        : notif.type === "scan_error"
                          ? ArrowPathIcon
                          : BoltIcon;

                  return (
                    <motion.div
                      key={notif.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ duration: 0.2 }}
                      className="flex items-center gap-3 border-b border-gray-800/60 px-1 py-3 last:border-b-0"
                    >
                      <IconComponent
                        className={`h-4 w-4 flex-shrink-0 ${tone}`}
                        aria-hidden="true"
                      />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-[13px] text-gray-200">{notif.message}</p>
                        <p className="mt-0.5 font-mono text-[10px] text-gray-600">
                          {new Date(notif.timestamp).toLocaleTimeString()}
                        </p>
                      </div>
                    </motion.div>
                  );
                })
              )}
            </div>
          </GlassCard>
        </div>
      </PageContainer>
    </motion.div>
  );
};

export default Dashboard;
