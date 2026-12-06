/**
 * Security Trends Dashboard Component
 * Displays security posture trends, metrics, and analytics
 * Features: severity trends, fix velocity, period comparison, projections
 */
import { useState } from "react";
import { motion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowTrendingUpIcon,
  ArrowTrendingDownIcon,
  MinusIcon,
  ExclamationTriangleIcon,
  ShieldCheckIcon,
  ViewfinderCircleIcon,
  ClockIcon,
  CheckCircleIcon,
  ArrowUpIcon,
  ArrowDownIcon,
  ChartBarSquareIcon,
  CalendarIcon,
  ChartBarIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";

// API Configuration - Production ready with environment variable support
const API_BASE_URL = import.meta.env.DEV
  ? "http://127.0.0.1:8000/api"
  : import.meta.env.VITE_API_URL || "/api";

const PANEL = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-5";
const WELL = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d]";

const TREND_TONES = {
  improving: "border-green-500/25 bg-green-500/[0.07] text-green-400",
  stable: "border-brass-500/25 bg-brass-500/[0.07] text-brass-300",
  degrading: "border-red-500/25 bg-red-500/[0.07] text-red-300",
};

// Trend direction indicator - Obsidian & Brass status tones
const TrendIndicator = ({ direction, value }) => {
  const icons = {
    improving: <ArrowTrendingUpIcon className="h-4 w-4" />,
    stable: <MinusIcon className="h-4 w-4" />,
    degrading: <ArrowTrendingDownIcon className="h-4 w-4" />,
  };

  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
        TREND_TONES[direction] || TREND_TONES.stable
      }`}
    >
      {icons[direction] || icons.stable}
      {value !== undefined && (
        <span>
          {value > 0 ? "+" : ""}
          {value.toFixed(1)}%
        </span>
      )}
    </span>
  );
};

// Circular progress indicator
const CircularProgress = ({ value, label, color = "blue", size = 120 }) => {
  const strokeWidth = 8;
  const radius = (size - strokeWidth) / 2;
  const circumference = radius * 2 * Math.PI;
  const offset = circumference - (value / 100) * circumference;

  const colorClasses = {
    blue: "stroke-blue-400",
    green: "stroke-green-500",
    red: "stroke-red-500",
    yellow: "stroke-brass-400",
  };

  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg className="-rotate-90" width={size} height={size}>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeWidth={strokeWidth}
          fill="none"
          className="stroke-gray-800"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeWidth={strokeWidth}
          fill="none"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          className={`${colorClasses[color]} transition-all duration-500`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-2xl leading-none text-white">{value.toFixed(0)}</span>
        <span className="mt-1 font-mono text-[9px] uppercase tracking-wider text-gray-600">
          {label}
        </span>
      </div>
    </div>
  );
};

// Metric card component
const MetricCard = ({ title, value, change, icon: Icon, trend, subtitle }) => (
  <div className={PANEL}>
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="font-mono text-[10px] uppercase tracking-wider text-gray-500">{title}</p>
        <div className="mt-1 flex items-baseline gap-2">
          <span className="font-display text-3xl leading-none text-white">{value}</span>
          {change !== undefined && (
            <span
              className={`flex items-center font-mono text-[10px] ${
                change >= 0 ? "text-green-400" : "text-red-300"
              }`}
            >
              {change >= 0 ? (
                <ArrowUpIcon className="inline h-3 w-3" />
              ) : (
                <ArrowDownIcon className="inline h-3 w-3" />
              )}
              {Math.abs(change)}%
            </span>
          )}
        </div>
        {subtitle && <p className="mt-1 text-xs text-gray-500">{subtitle}</p>}
      </div>
      {Icon && (
        <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-2">
          <Icon className="h-5 w-5 text-brass-300" />
        </div>
      )}
    </div>
    {trend && (
      <div className="mt-3 border-t border-gray-800/80 pt-3">
        <TrendIndicator direction={trend.direction} value={trend.value} />
      </div>
    )}
  </div>
);

// Severity trend chart
const SeverityTrendChart = ({ data }) => {
  if (!data || data.length === 0) {
    return <div className="py-8 text-center text-sm text-gray-500">No trend data available</div>;
  }

  const scoreTone = (score) => {
    if (score >= 80) return "border-green-500/25 bg-green-500/[0.07] text-green-400";
    if (score >= 60) return "border-brass-500/25 bg-brass-500/[0.07] text-brass-300";
    return "border-red-500/25 bg-red-500/[0.07] text-red-300";
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-800/80 text-left font-mono text-[9px] uppercase tracking-wider text-gray-500">
            <th className="pb-2 font-normal">Date</th>
            <th className="pb-2 text-center font-normal">Score</th>
            <th className="pb-2 text-center font-normal text-red-300/80">Critical</th>
            <th className="pb-2 text-center font-normal text-orange-300/80">High</th>
            <th className="pb-2 text-center font-normal text-brass-300/80">Medium</th>
            <th className="pb-2 text-center font-normal text-blue-300/80">Low</th>
            <th className="pb-2 text-center font-normal text-green-400/80">Fixed</th>
            <th className="pb-2 text-center font-normal text-bronze-300/80">New</th>
          </tr>
        </thead>
        <tbody>
          {data.slice(-8).map((point, index) => (
            <tr
              key={index}
              className="border-b border-gray-800/60 transition-colors hover:bg-white/[0.02]"
            >
              <td className="py-2 text-gray-300">
                {new Date(point.date).toLocaleDateString("en-US", {
                  month: "short",
                  day: "numeric",
                })}
              </td>
              <td className="py-2 text-center">
                <span
                  className={`inline-block rounded border px-2 py-0.5 font-mono text-[10px] ${scoreTone(
                    point.security_score
                  )}`}
                >
                  {point.security_score?.toFixed(0)}
                </span>
              </td>
              <td className="py-2 text-center font-mono text-red-300">{point.critical || 0}</td>
              <td className="py-2 text-center font-mono text-orange-300">{point.high || 0}</td>
              <td className="py-2 text-center font-mono text-brass-300">{point.medium || 0}</td>
              <td className="py-2 text-center font-mono text-blue-300">{point.low || 0}</td>
              <td className="py-2 text-center font-mono">
                {point.fixed > 0 && <span className="text-green-400">+{point.fixed}</span>}
              </td>
              <td className="py-2 text-center font-mono">
                {point.new > 0 && <span className="text-bronze-300">+{point.new}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

// Main component
const SecurityTrendsDashboard = ({ projectId = null }) => {
  const [period, setPeriod] = useState("weekly");

  // Fetch dashboard data
  const {
    data: dashboardData,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["security-trends-dashboard", projectId],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (projectId) params.append("project_id", projectId);

      const token = localStorage.getItem("access_token");
      const response = await fetch(`${API_BASE_URL}/enterprise/trends/dashboard?${params}`, {
        headers: {
          Authorization: token ? `Bearer ${token}` : "",
        },
      });
      if (!response.ok) throw new Error("Failed to fetch trends data");
      return response.json();
    },
    staleTime: 5 * 60 * 1000, // 5 minutes
    refetchInterval: 10 * 60 * 1000, // Refetch every 10 minutes
  });

  if (isLoading) {
    return (
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        className="flex h-64 flex-col items-center justify-center gap-3"
      >
        <div className="h-8 w-8 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Loading trends
        </span>
      </motion.div>
    );
  }

  if (error) {
    return (
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex items-start gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4 text-sm text-red-300"
      >
        <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
        <span>Error loading trends data: {error.message}</span>
      </motion.div>
    );
  }

  const data = dashboardData?.data || {};
  const current = data.current || {};
  const trends = data.trends || {};
  const charts = data.charts || {};
  const comparison = data.comparison || {};

  const staggerVariants = {
    hidden: { opacity: 0, y: 12 },
    visible: (i) => ({
      opacity: 1,
      y: 0,
      transition: { delay: i * 0.06, duration: 0.3 },
    }),
  };

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      className="space-y-6"
      variants={{ visible: { transition: { staggerChildren: 0.05 } } }}
    >
      <motion.div custom={0} variants={staggerVariants}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="font-display text-2xl text-white">Security Trends</h2>
            <p className="mt-1 text-sm text-gray-500">Track your security posture over time</p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-gray-300 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011]"
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
            </select>
            <button
              onClick={() => refetch()}
              aria-label="Refresh trends"
              className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-2 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              <ArrowPathIcon className="h-4 w-4" />
            </button>
          </div>
        </div>
      </motion.div>

      <motion.div custom={1} variants={staggerVariants}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
          <div className={`${PANEL} flex items-center justify-between`}>
            <div>
              <p className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                Security Score
              </p>
              <p className="mt-1 font-display text-3xl leading-none text-white">
                {current.security_score?.toFixed(0) || 0}
              </p>
              <div className="mt-2">
                <TrendIndicator direction={trends.direction} value={trends.improvement_pct} />
              </div>
            </div>
            <CircularProgress
              value={current.security_score || 0}
              label="Score"
              color={
                current.security_score >= 80
                  ? "green"
                  : current.security_score >= 60
                    ? "yellow"
                    : "red"
              }
              size={80}
            />
          </div>

          <div className={PANEL}>
            <p className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
              Risk Score
            </p>
            <p className="mt-1 font-display text-3xl leading-none text-white">
              {current.risk_score?.toFixed(0) || 0}
            </p>
            <p className="mt-1 text-xs text-gray-500">Lower is better</p>
            <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-gray-800">
              <div
                className={`h-full rounded-full transition-all ${
                  current.risk_score <= 30
                    ? "bg-green-500"
                    : current.risk_score <= 60
                      ? "bg-brass-400"
                      : "bg-red-500"
                }`}
                style={{ width: `${current.risk_score || 0}%` }}
              />
            </div>
          </div>

          <MetricCard
            title="Open Findings"
            value={current.open_findings || 0}
            subtitle={`${current.fixed_7d || 0} fixed this week`}
            icon={ExclamationTriangleIcon}
          />

          <MetricCard
            title="Fix Rate"
            value={`${((trends.fix_rate || 0) * 100).toFixed(0)}%`}
            subtitle="Fixed vs New ratio"
            icon={ViewfinderCircleIcon}
            trend={trends.fix_rate > 1 ? { direction: "improving" } : { direction: "degrading" }}
          />
        </div>
      </motion.div>

      <motion.div custom={2} variants={staggerVariants}>
        <div className={PANEL}>
          <h3 className="mb-4 font-display text-xl text-white">Current Severity Breakdown</h3>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            {[
              {
                label: "Critical",
                key: "critical",
                color: "bg-red-500",
                textColor: "text-red-300",
              },
              {
                label: "High",
                key: "high",
                color: "bg-orange-500",
                textColor: "text-orange-300",
              },
              {
                label: "Medium",
                key: "medium",
                color: "bg-brass-400",
                textColor: "text-brass-300",
              },
              {
                label: "Low",
                key: "low",
                color: "bg-blue-400",
                textColor: "text-blue-300",
              },
              {
                label: "Info",
                key: "info",
                color: "bg-gray-500",
                textColor: "text-gray-300",
              },
            ].map(({ label, key, color, textColor }) => (
              <div key={key} className={`${WELL} p-3 text-center`}>
                <div className={`mx-auto mb-2 h-1 w-8 rounded-full ${color}`} />
                <p className={`font-display text-2xl leading-none ${textColor}`}>
                  {current.severity_counts?.[key] || 0}
                </p>
                <p className="mt-1 font-mono text-[9px] uppercase tracking-wider text-gray-500">
                  {label}
                </p>
              </div>
            ))}
          </div>
        </div>
      </motion.div>

      <motion.div custom={3} variants={staggerVariants}>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Weekly Trends */}
          <div className={PANEL}>
            <h3 className="mb-4 font-display text-xl text-white">Weekly Severity Trends</h3>
            <SeverityTrendChart data={charts.weekly} />
          </div>

          {/* Quick Stats */}
          <div className={PANEL}>
            <h3 className="mb-4 font-display text-xl text-white">Quick Stats</h3>
            <div className="space-y-2.5">
              <div className={`${WELL} flex items-center justify-between p-3`}>
                <div className="flex items-center gap-3">
                  <ClockIcon className="h-5 w-5 text-brass-300" />
                  <span className="text-sm text-gray-300">Mean Time to Remediate</span>
                </div>
                <span className="font-mono text-sm text-white">
                  {current.mttr_hours ? `${(current.mttr_hours / 24).toFixed(1)} days` : "N/A"}
                </span>
              </div>

              <div className={`${WELL} flex items-center justify-between p-3`}>
                <div className="flex items-center gap-3">
                  <CheckCircleIcon className="h-5 w-5 text-green-400" />
                  <span className="text-sm text-gray-300">Compliance Rate</span>
                </div>
                <span className="font-mono text-sm text-white">
                  {((current.compliance_rate || 0) * 100).toFixed(0)}%
                </span>
              </div>

              <div className={`${WELL} flex items-center justify-between p-3`}>
                <div className="flex items-center gap-3">
                  <ShieldCheckIcon className="h-5 w-5 text-bronze-300" />
                  <span className="text-sm text-gray-300">Coverage</span>
                </div>
                <span className="font-mono text-sm text-white">
                  {((current.coverage || 0) * 100).toFixed(0)}%
                </span>
              </div>

              <div className={`${WELL} flex items-center justify-between p-3`}>
                <div className="flex items-center gap-3">
                  <ViewfinderCircleIcon className="h-5 w-5 text-brass-300" />
                  <span className="text-sm text-gray-300">Projected Score (30d)</span>
                </div>
                <span className="font-mono text-sm text-brass-300">
                  {trends.projected_score_30d?.toFixed(0) || "N/A"}
                </span>
              </div>

              {trends.time_to_target && (
                <div className="flex items-center justify-between rounded-onyx border border-green-500/25 bg-green-500/[0.04] p-3">
                  <div className="flex items-center gap-3">
                    <CalendarIcon className="h-5 w-5 text-green-400" />
                    <span className="text-sm text-gray-300">Days to Target Score (90)</span>
                  </div>
                  <span className="font-mono text-sm text-green-400">
                    ~{trends.time_to_target} days
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      </motion.div>

      {comparison.current_period && (
        <motion.div custom={4} variants={staggerVariants}>
          <div className={PANEL}>
            <h3 className="mb-4 font-display text-xl text-white">Period-over-Period Comparison</h3>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className={`${WELL} p-4 text-center`}>
                <p className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                  Security Score Change
                </p>
                <p
                  className={`mt-2 font-display text-3xl leading-none ${
                    comparison.changes?.security_score >= 0 ? "text-green-400" : "text-red-300"
                  }`}
                >
                  {comparison.changes?.security_score >= 0 ? "+" : ""}
                  {comparison.changes?.security_score?.toFixed(1) || 0}
                </p>
                <p className="mt-1 text-xs text-gray-500">vs previous 30 days</p>
              </div>

              <div className={`${WELL} p-4 text-center`}>
                <p className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                  Finding Change
                </p>
                <p
                  className={`mt-2 font-display text-3xl leading-none ${
                    comparison.changes?.findings_pct <= 0 ? "text-green-400" : "text-red-300"
                  }`}
                >
                  {comparison.changes?.findings_pct > 0 ? "+" : ""}
                  {comparison.changes?.findings_pct?.toFixed(1) || 0}%
                </p>
                <p className="mt-1 text-xs text-gray-500">vulnerability count</p>
              </div>

              <div className={`${WELL} p-4 text-center`}>
                <p className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                  Trend Direction
                </p>
                <div className="mt-3 flex items-center justify-center gap-2">
                  <TrendIndicator direction={comparison.changes?.direction || "stable"} />
                  <span className="text-sm font-medium capitalize text-gray-200">
                    {comparison.changes?.direction || "Stable"}
                  </span>
                </div>
              </div>
            </div>

            {/* Insights */}
            {comparison.insights && comparison.insights.length > 0 && (
              <div className="mt-4 border-t border-gray-800/80 pt-4">
                <h4 className="mb-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Key Insights
                </h4>
                <ul className="space-y-1.5">
                  {comparison.insights.map((insight, index) => (
                    <li key={index} className="flex items-start gap-2 text-sm text-gray-300">
                      <ChartBarSquareIcon className="mt-0.5 h-4 w-4 shrink-0 text-brass-300" />
                      {insight}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </motion.div>
      )}

      {/* Notable Changes */}
      {data.notable_changes && data.notable_changes.length > 0 && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          custom={5}
          variants={staggerVariants}
          className="rounded-panel border border-brass-500/25 bg-brass-500/[0.04] p-5"
        >
          <h4 className="mb-3 flex items-center gap-2 font-display text-lg text-brass-200">
            <ChartBarIcon className="h-5 w-5 text-brass-300" />
            Notable Changes
          </h4>
          <ul className="space-y-1.5">
            {data.notable_changes.map((change, index) => (
              <li key={index} className="flex items-start gap-2 text-sm text-gray-300">
                <ChartBarIcon className="mt-0.5 h-4 w-4 shrink-0 text-brass-300" />
                {change}
              </li>
            ))}
          </ul>
        </motion.div>
      )}
    </motion.div>
  );
};

export default SecurityTrendsDashboard;
