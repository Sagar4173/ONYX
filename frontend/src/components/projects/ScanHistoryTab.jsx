import { useState } from "react";
import { Link } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import {
  ArrowPathIcon,
  ClockIcon,
  EyeIcon,
  ChartBarIcon,
  ArrowsRightLeftIcon,
} from "@heroicons/react/24/outline";
import { CheckCircleIcon } from "@heroicons/react/24/solid";
import { Button, EmptyState } from "../ui/StyleComponents";
import { utils } from "../../services/api";

const STATUS_TONES = {
  completed: "border-green-500/25 bg-green-500/[0.07] text-green-400",
  partial: "border-amber-500/25 bg-amber-500/[0.07] text-amber-300",
  running: "border-brass-500/30 bg-brass-500/[0.08] text-brass-300",
  pending: "border-amber-500/25 bg-amber-500/[0.07] text-amber-300",
  failed: "border-red-500/25 bg-red-500/[0.07] text-red-300",
  cancelled: "border-gray-700 bg-gray-800/40 text-gray-400",
};

const ScanStatusBadge = ({ status }) => (
  <span
    className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[9px] uppercase tracking-eyebrow ${
      STATUS_TONES[status] || STATUS_TONES.failed
    }`}
  >
    {status === "running" && <ArrowPathIcon className="h-3 w-3 animate-spin" />}
    {status}
  </span>
);

const MiniSeverityBar = ({ findings }) => {
  if (!findings) return null;
  const total =
    (findings.critical || 0) +
      (findings.high || 0) +
      (findings.medium || 0) +
      (findings.low || 0) || 1;
  return (
    <div className="flex h-1.5 w-24 overflow-hidden rounded-full bg-gray-800">
      <div
        style={{
          width: `${((findings.critical || 0) / total) * 100}%`,
          backgroundColor: "#d06f66",
        }}
      />
      <div
        style={{ width: `${((findings.high || 0) / total) * 100}%`, backgroundColor: "#d78a4e" }}
      />
      <div
        style={{ width: `${((findings.medium || 0) / total) * 100}%`, backgroundColor: "#d3a747" }}
      />
      <div
        style={{ width: `${((findings.low || 0) / total) * 100}%`, backgroundColor: "#719fb4" }}
      />
    </div>
  );
};

const CompareOverlay = ({ scanA, scanB, onClose }) => {
  if (!scanA || !scanB) return null;
  const getFindings = (scan) => scan.findings_by_severity || {};
  return (
    <motion.div
      initial={{ height: 0, opacity: 0 }}
      animate={{ height: "auto", opacity: 1 }}
      exit={{ height: 0, opacity: 0 }}
      className="overflow-hidden"
    >
      <div className="rounded-panel border border-brass-500/25 bg-[#0e1011] p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="flex items-center gap-2 font-display text-lg text-white">
            <ArrowsRightLeftIcon className="h-4 w-4 text-brass-400" />
            Scan Comparison
          </h3>
          <button
            onClick={onClose}
            className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500 transition-colors hover:text-white"
          >
            Close
          </button>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {[scanA, scanB].map((scan, i) => (
            <div key={i} className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4">
              <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Scan #{scan.id?.slice(-8)}
              </p>
              <div className="mt-3 space-y-2">
                {["critical", "high", "medium", "low"].map((sev) => {
                  const countA = getFindings(scanA)[sev] || 0;
                  const countB = getFindings(scanB)[sev] || 0;
                  const diff = countB - countA;
                  return (
                    <div key={sev} className="flex items-center justify-between text-sm">
                      <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                        {sev}
                      </span>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm text-white">
                          {scan === scanA ? countA : countB}
                        </span>
                        {i === 1 && diff !== 0 && (
                          <span
                            className={`font-mono text-[10px] ${diff > 0 ? "text-red-300" : "text-green-400"}`}
                          >
                            {diff > 0 ? `+${diff}` : diff}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>
    </motion.div>
  );
};

const ScanHistoryTab = ({ scanHistory, scanHistoryLoading, onStartScan, isStarting }) => {
  const [viewMode, setViewMode] = useState("list");
  const [compareIds, setCompareIds] = useState([]);
  const [showCompare, setShowCompare] = useState(false);

  const reports = scanHistory?.reports || [];

  const handleToggleCompare = (id) => {
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 2) return [prev[1], id];
      return [...prev, id];
    });
  };

  if (scanHistoryLoading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map((i) => (
          <div
            key={i}
            className="animate-pulse rounded-panel border border-gray-800/80 bg-[#0e1011] p-5"
          >
            <div className="mb-2 h-3 w-1/4 rounded bg-gray-800" />
            <div className="h-3 w-1/2 rounded bg-gray-800" />
          </div>
        ))}
      </div>
    );
  }

  if (!reports.length) {
    return (
      <div className="space-y-6">
        <div>
          <p className="eyebrow">History</p>
          <h3 className="mt-1 font-display text-2xl text-white">Scans</h3>
        </div>
        <EmptyState
          icon={<ChartBarIcon className="h-12 w-12" />}
          title="No scans yet"
          description="Run your first security scan to build a history here."
          action={
            <Button
              variant="primary"
              onClick={onStartScan}
              disabled={isStarting}
              isLoading={isStarting}
            >
              Start First Scan
            </Button>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h3 className="font-display text-xl text-white">Scan History</h3>
          <div className="flex rounded-onyx border border-gray-800/80 bg-[#0b0c0d] p-0.5">
            {["list", "timeline"].map((mode) => (
              <button
                key={mode}
                onClick={() => setViewMode(mode)}
                className={`rounded-[7px] px-3 py-1 font-mono text-[10px] uppercase tracking-wider transition-colors ${
                  viewMode === mode
                    ? "bg-brass-400/10 text-brass-300"
                    : "text-gray-600 hover:text-gray-300"
                }`}
              >
                {mode}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-2.5">
          {compareIds.length === 2 && (
            <button
              onClick={() => setShowCompare(!showCompare)}
              className="rounded-onyx border border-brass-500/30 bg-brass-500/[0.08] px-3 py-1.5 font-mono text-[10px] uppercase tracking-eyebrow text-brass-300 transition-colors hover:bg-brass-500/15"
            >
              {showCompare ? "Hide Compare" : "Compare Scans"}
            </button>
          )}
          <button
            onClick={onStartScan}
            disabled={isStarting}
            className="rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:opacity-50"
          >
            {isStarting ? "Starting..." : "New Scan"}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {showCompare && compareIds.length === 2 && (
          <CompareOverlay
            scanA={reports.find((r) => r.id === compareIds[0])}
            scanB={reports.find((r) => r.id === compareIds[1])}
            onClose={() => {
              setShowCompare(false);
              setCompareIds([]);
            }}
          />
        )}
      </AnimatePresence>

      <div className={viewMode === "timeline" ? "relative" : "space-y-3"}>
        {viewMode === "timeline" && (
          <div className="absolute bottom-0 left-8 top-0 w-px bg-gray-800" />
        )}
        {reports.map((scan, index) => (
          <motion.div
            key={scan.id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.03, duration: 0.2 }}
            className={viewMode === "timeline" ? "relative ml-4 flex items-start" : ""}
          >
            {viewMode === "timeline" && (
              <div
                className={`absolute left-0 z-10 mt-5 h-3 w-3 -translate-x-1/2 rounded-full border-2 ${
                  scan.status === "completed"
                    ? "border-green-400 bg-green-500"
                    : scan.status === "partial"
                      ? "border-amber-400 bg-amber-500"
                      : scan.status === "failed"
                        ? "border-red-400 bg-red-500"
                        : scan.status === "cancelled"
                          ? "border-gray-500 bg-gray-600"
                          : "border-gray-600 bg-gray-800"
                }`}
              />
            )}
            <div
              className={`flex-1 rounded-panel border bg-[#0e1011] p-4 transition-colors ${
                viewMode === "timeline" ? "ml-8" : ""
              } ${
                index === 0 && (scan.status === "completed" || scan.status === "partial")
                  ? "border-brass-500/30"
                  : "border-gray-800/80 hover:border-gray-700"
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="mb-2 flex flex-wrap items-center gap-2.5">
                    <h4 className="font-mono text-sm text-white">Scan #{scan.id?.slice(-8)}</h4>
                    <ScanStatusBadge status={scan.status} />
                    {index === 0 && (scan.status === "completed" || scan.status === "partial") && (
                      <span className="rounded-full border border-brass-500/30 bg-brass-500/[0.08] px-2 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-300">
                        Latest
                      </span>
                    )}
                  </div>
                  <div className="mb-2 flex flex-wrap items-center gap-4 text-xs text-gray-500">
                    <span className="flex items-center gap-1.5">
                      <ClockIcon className="h-3.5 w-3.5" />
                      <span>{utils.formatRelativeDate(scan.created_at)}</span>
                    </span>
                    <span>Branch: {scan.branch || "main"}</span>
                    {scan.duration_seconds && (
                      <span>{utils.formatDuration(scan.duration_seconds)}</span>
                    )}
                  </div>
                  {(scan.status === "completed" || scan.status === "partial") && (
                    <div className="flex flex-wrap items-center gap-3">
                      <MiniSeverityBar findings={scan.findings_by_severity} />
                      {scan.status === "completed" &&
                        (scan.total_findings === 0 ||
                          (!scan.findings_by_severity?.critical &&
                            !scan.findings_by_severity?.high &&
                            !scan.findings_by_severity?.medium &&
                            !scan.findings_by_severity?.low)) && (
                          <span className="flex items-center gap-1.5 rounded-full border border-green-500/25 bg-green-500/[0.07] px-2 py-1 font-mono text-[9px] uppercase tracking-eyebrow text-green-400">
                            <CheckCircleIcon className="h-3 w-3" />
                            No Issues Found
                          </span>
                        )}
                    </div>
                  )}
                </div>
                <div className="flex flex-shrink-0 items-center gap-1">
                  <label
                    className={`rounded-onyx border p-2 transition-colors ${
                      compareIds.includes(scan.id)
                        ? "border-brass-500/40 bg-brass-500/10 text-brass-300"
                        : "border-transparent text-gray-600 hover:border-gray-800 hover:text-gray-300"
                    }`}
                    title="Compare this scan"
                  >
                    <input
                      type="checkbox"
                      checked={compareIds.includes(scan.id)}
                      onChange={() => handleToggleCompare(scan.id)}
                      className="sr-only"
                    />
                    <ArrowsRightLeftIcon className="h-4 w-4" />
                  </label>
                  {(scan.status === "completed" || scan.status === "partial") && (
                    <Link
                      to={`/report/${scan.id}`}
                      className="rounded-onyx border border-transparent p-2 text-gray-600 transition-colors hover:border-gray-800 hover:text-white"
                      title="Open report"
                    >
                      <EyeIcon className="h-4 w-4" />
                    </Link>
                  )}
                </div>
              </div>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
};

export default ScanHistoryTab;
