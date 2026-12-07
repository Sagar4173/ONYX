import { useState } from "react";
import { motion } from "framer-motion";
import {
  ChartBarIcon,
  ShieldCheckIcon,
  ExclamationTriangleIcon,
  DocumentTextIcon,
  FolderIcon,
  CalendarDaysIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import { PageContainer, PageHeader, GlassCard, SectionHeader, ErrorState } from "../layouts";
import ParticleBackground from "../components/projects/ParticleBackground";
import MetricCard from "../components/projects/MetricCard";
import useAnalyticsData from "../hooks/useAnalyticsData";
import SeverityDistribution from "../components/analytics/SeverityDistribution";
import ScanTypeDistribution from "../components/analytics/ScanTypeDistribution";
import RecentScansTimeline from "../components/analytics/RecentScansTimeline";
import TopProjects from "../components/analytics/TopProjects";
import ScannerPerformance from "../components/analytics/ScannerPerformance";
import TimePeriodSelector from "../components/analytics/TimePeriodSelector";
import SecurityTrendsDashboard from "../components/security/SecurityTrendsDashboard";

const containerAnim = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06 } },
};
const itemAnim = {
  hidden: { opacity: 0, y: 15 },
  show: { opacity: 1, y: 0 },
};

const cardColors = {
  scans: "#d3a747",
  vulns: "#d06f66",
  score: "#5daf78",
  projects: "#719fb4",
};

const Analytics = () => {
  const [daysBack, setDaysBack] = useState(30);
  const {
    vulnSummary,
    totalVulnerabilities,
    totalScans,
    avgSecurityScore,
    totalProjects,
    topProjects,
    scannerPerformance,
    analytics,
    reports,
    isLoading,
    hasError,
    refetch,
  } = useAnalyticsData(daysBack);

  if (hasError) {
    return (
      <PageContainer>
        <div className="max-w-7xl mx-auto relative z-10">
          <ErrorState
            title="Failed to Load Analytics"
            message="Unable to fetch analytics data. Please try again."
            onRetry={refetch}
          />
        </div>
      </PageContainer>
    );
  }

  return (
    <div className="relative min-h-screen">
      <ParticleBackground />
      <PageContainer>
        <div className="max-w-7xl mx-auto relative z-10">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
            <PageHeader
              title="Analytics"
              description="Security insights, vulnerability trends, and scan metrics"
              icon={ChartBarIcon}
              breadcrumb={["Analytics"]}
            />
            <div className="flex items-center gap-3">
              <TimePeriodSelector value={daysBack} onChange={setDaysBack} />
              <button
                onClick={() => refetch()}
                aria-label="Refresh analytics data"
                className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-2 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
              >
                <ArrowPathIcon className="h-5 w-5" />
              </button>
            </div>
          </div>

          {analytics?.period && (
            <div className="mb-6 flex items-center gap-2 rounded-onyx border border-gray-800/70 bg-[#0b0c0d] px-4 py-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              <CalendarDaysIcon className="h-3.5 w-3.5" />
              <span>
                Showing data from {new Date(analytics.period.start_date).toLocaleDateString()} to{" "}
                {new Date(analytics.period.end_date).toLocaleDateString()}
              </span>
            </div>
          )}

          <motion.div
            className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8"
            variants={containerAnim}
            initial="hidden"
            animate="show"
          >
            <motion.div variants={itemAnim}>
              <MetricCard
                icon={DocumentTextIcon}
                label="Total Scans"
                value={isLoading ? 0 : totalScans}
                color={cardColors.scans}
              />
            </motion.div>
            <motion.div variants={itemAnim}>
              <MetricCard
                icon={ExclamationTriangleIcon}
                label="Total Vulnerabilities"
                value={isLoading ? 0 : totalVulnerabilities}
                color={cardColors.vulns}
              />
            </motion.div>
            <motion.div variants={itemAnim}>
              <MetricCard
                icon={ShieldCheckIcon}
                label="Avg Security Score"
                value={isLoading ? 0 : Math.round(avgSecurityScore)}
                color={cardColors.score}
                formatter={(v) => `${v}/100`}
              />
            </motion.div>
            <motion.div variants={itemAnim}>
              <MetricCard
                icon={FolderIcon}
                label="Active Projects"
                value={isLoading ? 0 : totalProjects}
                color={cardColors.projects}
              />
            </motion.div>
          </motion.div>

          <motion.div
            className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8"
            variants={containerAnim}
            initial="hidden"
            animate="show"
          >
            <motion.div variants={itemAnim}>
              <GlassCard>
                <SectionHeader
                  title="Vulnerability Severity"
                  description="Distribution across severity levels"
                />
                {isLoading ? (
                  <div className="h-[200px] bg-gray-800/30 animate-pulse rounded-panel border border-gray-800/70" />
                ) : (
                  <SeverityDistribution data={vulnSummary} />
                )}
              </GlassCard>
            </motion.div>
            <motion.div variants={itemAnim}>
              <GlassCard>
                <SectionHeader title="Scanner Activity" description="Breakdown by scanner type" />
                {isLoading ? (
                  <div className="h-[200px] bg-gray-800/30 animate-pulse rounded-panel border border-gray-800/70" />
                ) : (
                  <ScanTypeDistribution data={scannerPerformance} />
                )}
              </GlassCard>
            </motion.div>
          </motion.div>

          <motion.div
            className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8"
            variants={containerAnim}
            initial="hidden"
            animate="show"
          >
            <motion.div variants={itemAnim}>
              <GlassCard>
                <SectionHeader
                  title="Top Projects by Findings"
                  description="Projects with the most security findings"
                />
                {isLoading ? (
                  <div className="space-y-3">
                    {[...Array(5)].map((_, i) => (
                      <div
                        key={i}
                        className="h-16 bg-gray-800/30 animate-pulse rounded-panel border border-gray-800/70"
                      />
                    ))}
                  </div>
                ) : (
                  <TopProjects projects={topProjects} />
                )}
              </GlassCard>
            </motion.div>
            <motion.div variants={itemAnim}>
              <GlassCard>
                <SectionHeader
                  title="Scanner Performance"
                  description="Success rates and average durations"
                />
                {isLoading ? (
                  <div className="space-y-3">
                    {[...Array(4)].map((_, i) => (
                      <div
                        key={i}
                        className="h-16 bg-gray-800/30 animate-pulse rounded-panel border border-gray-800/70"
                      />
                    ))}
                  </div>
                ) : (
                  <ScannerPerformance scanners={scannerPerformance} />
                )}
              </GlassCard>
            </motion.div>
          </motion.div>

          <motion.div variants={itemAnim} initial="hidden" animate="show">
            <GlassCard>
              <SectionHeader
                title="Recent Scan Activity"
                description="Latest security scans and their results"
              />
              <RecentScansTimeline scans={reports || []} />
            </GlassCard>
          </motion.div>

          <div className="mt-8">
            <SecurityTrendsDashboard />
          </div>
        </div>
      </PageContainer>
    </div>
  );
};

export default Analytics;
