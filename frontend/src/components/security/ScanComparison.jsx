/**
 * Scan Comparison Component
 * Compare two security scans to show fixed, new, and unchanged vulnerabilities
 * Features: delta analysis, remediation tracking, regression detection
 */
import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import {
  CheckCircleIcon,
  XCircleIcon,
  ExclamationTriangleIcon,
  ArrowRightIcon,
  ArrowsUpDownIcon,
  ArrowPathIcon,
  DocumentTextIcon,
  ArrowsRightLeftIcon,
  ArrowTrendingUpIcon,
  ArrowTrendingDownIcon,
  MinusIcon,
  FunnelIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  ArrowDownTrayIcon,
} from "@heroicons/react/24/outline";

import { enterpriseAPI, reportsAPI } from "@services/api";

const PANEL = "rounded-panel border border-gray-800/80 bg-[#0e1011]";
const WELL = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d]";

const SELECT_CLASSES =
  "w-full cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-gray-200 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011]";

const SEVERITY_TONES = {
  critical: "border-red-500/25 bg-red-500/[0.07] text-red-300",
  high: "border-orange-500/25 bg-orange-500/[0.07] text-orange-300",
  medium: "border-brass-500/25 bg-brass-500/[0.07] text-brass-300",
  low: "border-blue-500/25 bg-blue-500/[0.07] text-blue-300",
  info: "border-gray-700 bg-gray-800/40 text-gray-400",
};

// Severity badge component
const SeverityBadge = ({ severity }) => (
  <span
    className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
      SEVERITY_TONES[severity] || SEVERITY_TONES.info
    }`}
  >
    {severity?.toUpperCase()}
  </span>
);

const CHANGE_CONFIG = {
  fixed: {
    color: "border-green-500/25 bg-green-500/[0.07] text-green-400",
    icon: CheckCircleIcon,
    label: "Fixed",
  },
  new: {
    color: "border-red-500/25 bg-red-500/[0.07] text-red-300",
    icon: XCircleIcon,
    label: "New",
  },
  reintroduced: {
    color: "border-bronze-500/25 bg-bronze-500/[0.07] text-bronze-300",
    icon: ArrowPathIcon,
    label: "Reintroduced",
  },
  modified: {
    color: "border-brass-500/25 bg-brass-500/[0.07] text-brass-300",
    icon: ArrowsUpDownIcon,
    label: "Modified",
  },
  unchanged: {
    color: "border-gray-700 bg-gray-800/40 text-gray-400",
    icon: MinusIcon,
    label: "Unchanged",
  },
};

// Change type badge
const ChangeTypeBadge = ({ type }) => {
  const { color, icon: Icon, label } = CHANGE_CONFIG[type] || CHANGE_CONFIG.unchanged;

  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${color}`}
    >
      <Icon className="h-3 w-3" />
      {label}
    </span>
  );
};

// Finding row component
const FindingRow = ({ finding, changeType, severityChange }) => {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="border-b border-gray-800/70 last:border-0">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between gap-3 p-3 text-left transition-colors hover:bg-white/[0.02] focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brass-400/40"
      >
        <div className="flex min-w-0 flex-1 items-center gap-3">
          {expanded ? (
            <ChevronDownIcon className="h-4 w-4 shrink-0 text-gray-500" />
          ) : (
            <ChevronRightIcon className="h-4 w-4 shrink-0 text-gray-500" />
          )}
          <ChangeTypeBadge type={changeType} />
          <SeverityBadge severity={finding.severity} />
          <span className="truncate text-sm font-medium text-white">{finding.title}</span>
        </div>
        <div className="flex items-center gap-3 font-mono text-[10px] tracking-wide text-gray-500">
          <span className="hidden md:inline">{finding.scanner}</span>
          <span className="hidden max-w-[200px] truncate lg:inline">{finding.file_path}</span>
          {severityChange && (
            <span className="rounded border border-brass-500/25 bg-brass-500/[0.07] px-2 py-0.5 uppercase text-brass-300">
              {severityChange.from} → {severityChange.to}
            </span>
          )}
        </div>
      </button>

      {expanded && (
        <div className={`${WELL} mx-3 mb-3 space-y-2 p-4`}>
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                Rule ID:
              </span>
              <span className="ml-2 font-mono text-gray-300">{finding.rule_id}</span>
            </div>
            <div>
              <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                Line:
              </span>
              <span className="ml-2 text-gray-300">{finding.line}</span>
            </div>
          </div>
          <div className="text-sm">
            <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
              File:
            </span>
            <span className="ml-2 break-all font-mono text-gray-300">{finding.file_path}</span>
          </div>
        </div>
      )}
    </div>
  );
};

const SUMMARY_TONES = {
  green: "border-green-500/25 bg-green-500/[0.05] text-green-400",
  red: "border-red-500/25 bg-red-500/[0.05] text-red-300",
  purple: "border-bronze-500/25 bg-bronze-500/[0.05] text-bronze-300",
  yellow: "border-brass-500/25 bg-brass-500/[0.05] text-brass-300",
  gray: "border-gray-800 bg-[#0b0c0d] text-gray-400",
  blue: "border-blue-500/25 bg-blue-500/[0.05] text-blue-300",
};

// Summary card component
const SummaryCard = ({ label, value, icon: Icon, color, description }) => {
  const tone = SUMMARY_TONES[color] || SUMMARY_TONES.gray;
  return (
    <div className={`rounded-onyx border p-4 ${tone}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-mono text-[9px] uppercase tracking-eyebrow opacity-80">
            {label}
          </p>
          <p className="mt-1 font-display text-2xl leading-none">{value}</p>
          {description && (
            <p className="mt-1.5 text-[10px] leading-snug text-gray-500">{description}</p>
          )}
        </div>
        <Icon className="h-6 w-6 shrink-0 opacity-50" />
      </div>
    </div>
  );
};

const ScanInfoCard = ({ title, scan }) => (
  <div className={`${PANEL} p-5`}>
    <h4 className="mb-3 flex items-center gap-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
      <DocumentTextIcon className="h-4 w-4 text-brass-300" />
      {title}
    </h4>
    <div className="space-y-2 text-sm">
      <div className="flex justify-between gap-3">
        <span className="text-gray-500">Date:</span>
        <span className="text-right text-gray-300">
          {scan?.timestamp ? new Date(scan.timestamp).toLocaleString() : "N/A"}
        </span>
      </div>
      <div className="flex justify-between gap-3">
        <span className="text-gray-500">Branch:</span>
        <span className="flex items-center gap-1 text-gray-300">
          <ArrowsRightLeftIcon className="h-3 w-3" />
          {scan?.branch || "N/A"}
        </span>
      </div>
      <div className="flex justify-between gap-3">
        <span className="text-gray-500">Findings:</span>
        <span className="font-mono text-gray-200">{scan?.total_findings || 0}</span>
      </div>
    </div>
  </div>
);

// Main component
const ScanComparison = ({ baseScanId = null, compareScanId = null, projectName = null }) => {
  const [selectedBaseScan, setSelectedBaseScan] = useState(baseScanId);
  const [selectedCompareScan, setSelectedCompareScan] = useState(compareScanId);
  const [activeTab, setActiveTab] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");

  // Fetch comparison data
  const {
    data: comparisonData,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["scan-comparison", selectedBaseScan, selectedCompareScan],
    queryFn: async () => {
      if (!selectedBaseScan || !selectedCompareScan) return null;
      const response = await enterpriseAPI.compareScans({
        baseScanId: selectedBaseScan,
        compareScanId: selectedCompareScan,
      });
      return response;
    },
    enabled: !!selectedBaseScan && !!selectedCompareScan,
  });

  // Fetch available scans for selection from real API
  const { data: scansData } = useQuery({
    queryKey: ["available-scans", projectName],
    queryFn: async () => {
      const response = projectName
        ? await reportsAPI.getProjectReports(projectName, {
            limit: 50,
            sort_by: "created_at",
            sort_order: "desc",
          })
        : await reportsAPI.getReports({ limit: 50, sort_by: "created_at", sort_order: "desc" });
      // Transform reports to scan format
      const reports = response?.reports || response || [];
      const scans = (Array.isArray(reports) ? reports : []).map((report) => ({
        id: report.id || report._id,
        timestamp: report.created_at,
        branch: report.branch || report.repository_branch || "main",
        findings:
          report.total_findings ||
          Object.values(report.findings_by_severity || {}).reduce((a, b) => a + b, 0) ||
          0,
        status: report.status,
        scan_type: report.scan_type,
      }));
      return { scans };
    },
    enabled: true,
  });

  const data = comparisonData?.data || {};
  const summary = data.summary || {};
  const details = data.details || {};

  // Filter findings based on active tab and severity
  const getFilteredFindings = () => {
    let findings = [];

    if (activeTab === "all" || activeTab === "fixed") {
      findings = [
        ...findings,
        ...(details.fixed || []).map((f) => ({ ...f, _changeType: "fixed" })),
      ];
    }
    if (activeTab === "all" || activeTab === "new") {
      findings = [...findings, ...(details.new || []).map((f) => ({ ...f, _changeType: "new" }))];
    }
    if (activeTab === "all" || activeTab === "reintroduced") {
      findings = [
        ...findings,
        ...(details.reintroduced || []).map((f) => ({
          ...f,
          _changeType: "reintroduced",
        })),
      ];
    }
    if (activeTab === "modified") {
      findings = [
        ...findings,
        ...(details.modified || []).map((f) => ({
          ...f,
          _changeType: "modified",
        })),
      ];
    }

    if (severityFilter !== "all") {
      findings = findings.filter((f) => f.finding?.severity === severityFilter);
    }

    return findings;
  };

  const filteredFindings = getFilteredFindings();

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
            <h2 className="font-display text-2xl text-white">Scan Comparison</h2>
            <p className="mt-1 text-sm text-gray-500">
              Compare security scans to track remediation progress
            </p>
          </div>
          <button
            onClick={() => refetch()}
            disabled={!selectedBaseScan || !selectedCompareScan}
            className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
          >
            <ArrowPathIcon className="h-4 w-4" />
            Compare
          </button>
        </div>
      </motion.div>

      <motion.div custom={1} variants={staggerVariants}>
        <div className={`${PANEL} p-5`}>
          <div className="flex items-end gap-4">
            <div className="min-w-0 flex-1">
              <label className="mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Base Scan (Older)
              </label>
              <select
                value={selectedBaseScan || ""}
                onChange={(e) => setSelectedBaseScan(e.target.value)}
                className={SELECT_CLASSES}
              >
                <option value="">Select base scan...</option>
                {scansData?.scans?.map((scan) => (
                  <option key={scan.id} value={scan.id}>
                    {new Date(scan.timestamp).toLocaleDateString()} - {scan.branch} ({scan.findings}{" "}
                    findings)
                  </option>
                ))}
              </select>
            </div>

            <ArrowRightIcon className="mb-2.5 h-5 w-5 shrink-0 text-gray-600" />

            <div className="min-w-0 flex-1">
              <label className="mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Compare Scan (Newer)
              </label>
              <select
                value={selectedCompareScan || ""}
                onChange={(e) => setSelectedCompareScan(e.target.value)}
                className={SELECT_CLASSES}
              >
                <option value="">Select compare scan...</option>
                {scansData?.scans?.map((scan) => (
                  <option key={scan.id} value={scan.id}>
                    {new Date(scan.timestamp).toLocaleDateString()} - {scan.branch} ({scan.findings}{" "}
                    findings)
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>
      </motion.div>

      <AnimatePresence mode="wait">
        {isLoading && (
          <motion.div
            key="loading"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="flex h-64 flex-col items-center justify-center gap-3"
          >
            <div className="h-8 w-8 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Comparing scans
            </span>
          </motion.div>
        )}

        {error && (
          <motion.div
            key="error"
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="flex items-start gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4 text-sm text-red-300"
          >
            <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
            <span>Error comparing scans: {error.message}</span>
          </motion.div>
        )}
      </AnimatePresence>

      {data.summary && (
        <motion.div custom={2} variants={staggerVariants} className="space-y-6">
          {/* Summary Cards */}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
            <SummaryCard
              label="Fixed"
              value={summary.fixed || 0}
              icon={CheckCircleIcon}
              color="green"
              description="Vulnerabilities remediated"
            />
            <SummaryCard
              label="New"
              value={summary.new || 0}
              icon={XCircleIcon}
              color="red"
              description="Newly introduced"
            />
            <SummaryCard
              label="Reintroduced"
              value={summary.reintroduced || 0}
              icon={ArrowPathIcon}
              color="purple"
              description="Previously fixed, now back"
            />
            <SummaryCard
              label="Modified"
              value={summary.modified || 0}
              icon={ArrowsUpDownIcon}
              color="yellow"
              description="Severity changed"
            />
            <SummaryCard
              label="Net Change"
              value={summary.net_change > 0 ? `+${summary.net_change}` : summary.net_change}
              icon={summary.net_change <= 0 ? ArrowTrendingDownIcon : ArrowTrendingUpIcon}
              color={summary.net_change <= 0 ? "green" : "red"}
              description="New - Fixed"
            />
            <SummaryCard
              label="Improvement"
              value={summary.improvement_score?.toFixed(1) || 0}
              icon={summary.improvement_score >= 0 ? ArrowTrendingUpIcon : ArrowTrendingDownIcon}
              color={summary.improvement_score >= 0 ? "blue" : "red"}
              description="Weighted score"
            />
          </div>

          {/* Scan Info */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <ScanInfoCard title="Base Scan" scan={data.base_scan} />
            <ScanInfoCard title="Compare Scan" scan={data.compare_scan} />
          </div>

          {/* Analysis Insights */}
          {data.analysis && (
            <div className="rounded-panel border border-brass-500/25 bg-brass-500/[0.04] p-5">
              <h4 className="mb-3 font-display text-lg text-brass-200">{data.analysis.summary}</h4>

              {data.analysis.highlights?.length > 0 && (
                <div className="mb-3">
                  <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                    Highlights:
                  </p>
                  <ul className="space-y-1 text-sm text-gray-300">
                    {data.analysis.highlights.map((h, i) => (
                      <li key={i}>{h}</li>
                    ))}
                  </ul>
                </div>
              )}

              {data.analysis.recommendations?.length > 0 && (
                <div>
                  <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                    Recommendations:
                  </p>
                  <ul className="space-y-1 text-sm text-gray-300">
                    {data.analysis.recommendations.map((r, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <ArrowRightIcon className="mt-1 h-3 w-3 shrink-0 text-brass-300" />
                        {r}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* Findings List */}
          <div className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
            {/* Tabs */}
            <div className="flex items-center gap-2 overflow-x-auto border-b border-gray-800/80 p-3">
              {[
                {
                  key: "all",
                  label: "All Changes",
                  count: (summary.fixed || 0) + (summary.new || 0) + (summary.reintroduced || 0),
                },
                { key: "fixed", label: "Fixed", count: summary.fixed || 0 },
                { key: "new", label: "New", count: summary.new || 0 },
                {
                  key: "reintroduced",
                  label: "Reintroduced",
                  count: summary.reintroduced || 0,
                },
                {
                  key: "modified",
                  label: "Modified",
                  count: summary.modified || 0,
                },
              ].map((tab) => (
                <button
                  key={tab.key}
                  onClick={() => setActiveTab(tab.key)}
                  className={`flex items-center gap-2 whitespace-nowrap rounded-onyx border px-3 py-1.5 text-sm transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                    activeTab === tab.key
                      ? "border-brass-500/35 bg-brass-500/10 text-brass-200"
                      : "border-transparent text-gray-500 hover:bg-white/[0.03] hover:text-gray-300"
                  }`}
                >
                  {tab.label}
                  <span className="rounded border border-gray-800 bg-[#0b0c0d] px-1.5 py-0.5 font-mono text-[9px] text-gray-500">
                    {tab.count}
                  </span>
                </button>
              ))}

              <div className="ml-auto flex shrink-0 items-center gap-2">
                <FunnelIcon className="h-4 w-4 text-gray-600" />
                <select
                  value={severityFilter}
                  onChange={(e) => setSeverityFilter(e.target.value)}
                  className="cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-gray-300 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011]"
                >
                  <option value="all">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>
            </div>

            {/* Findings */}
            <div className="max-h-[500px] overflow-y-auto">
              {filteredFindings.length === 0 ? (
                <div className="py-12 text-center text-sm text-gray-500">
                  No findings match the current filters
                </div>
              ) : (
                filteredFindings.map((item, index) => (
                  <FindingRow
                    key={index}
                    finding={item.finding}
                    changeType={item._changeType || item.change_type}
                    severityChange={item.severity_change}
                  />
                ))
              )}
            </div>
          </div>

          {/* Export Button */}
          <div className="flex justify-end">
            <button className="flex items-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2 text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40">
              <ArrowDownTrayIcon className="h-4 w-4 text-brass-300" />
              Export Comparison Report
            </button>
          </div>
        </motion.div>
      )}

      {!data.summary && !isLoading && !error && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          custom={3}
          variants={staggerVariants}
          className="rounded-panel border border-gray-800/80 bg-[#0e1011] py-12 text-center"
        >
          <ArrowsUpDownIcon className="mx-auto mb-4 h-12 w-12 text-gray-600" />
          <p className="text-sm text-gray-500">Select two scans to compare</p>
        </motion.div>
      )}
    </motion.div>
  );
};

export default ScanComparison;
