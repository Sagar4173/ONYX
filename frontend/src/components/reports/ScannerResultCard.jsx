import { motion } from "framer-motion";
import { CpuChipIcon } from "@heroicons/react/24/outline";
import { StatusBadge } from "./ReportBadges";

const severityColors = {
  critical: "bg-red-500",
  high: "bg-orange-500",
  medium: "bg-brass-400",
  low: "bg-blue-400",
  info: "bg-gray-500",
};

const badgeColors = {
  critical: "border-red-500/25 bg-red-500/[0.07] text-red-300",
  high: "border-orange-500/25 bg-orange-500/[0.07] text-orange-300",
  medium: "border-brass-500/25 bg-brass-500/[0.07] text-brass-300",
  low: "border-blue-500/25 bg-blue-500/[0.07] text-blue-300",
  info: "border-gray-700 bg-gray-800/40 text-gray-400",
};

const itemAnim = { hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } };

const ScannerResultCard = ({ scanResult, index: _index }) => {
  const summary = scanResult.summary || {};
  const totalSeverity = Object.values(summary).reduce(
    (a, b) => a + (typeof b === "number" ? b : 0),
    0
  );
  const findingsCount = scanResult.findings_count || totalSeverity || 0;
  const isNonNumericSummary =
    typeof scanResult.summary === "object" &&
    Object.keys(scanResult.summary).length > 0 &&
    Object.values(scanResult.summary).every((v) => typeof v !== "number");

  return (
    <motion.div
      variants={itemAnim}
      className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center font-mono text-sm uppercase tracking-wider text-white">
          <CpuChipIcon className="mr-2 h-4 w-4 text-brass-300" />
          {scanResult.scanner}
        </h3>
        <StatusBadge status={scanResult.status} />
      </div>

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-3">
        <div className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-3">
          <p className="font-mono text-[9px] uppercase tracking-wider text-gray-600">Findings</p>
          <p className="mt-1 font-display text-xl leading-none text-white">{findingsCount}</p>
        </div>
        <div className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-3">
          <p className="font-mono text-[9px] uppercase tracking-wider text-gray-600">Duration</p>
          <p className="mt-1 font-display text-xl leading-none text-white">
            {scanResult.duration_seconds ? `${Math.round(scanResult.duration_seconds)}s` : "N/A"}
          </p>
        </div>
        <div className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-3">
          <p className="font-mono text-[9px] uppercase tracking-wider text-gray-600">Status</p>
          <p className="mt-1 font-mono text-sm uppercase tracking-wider text-white">
            {scanResult.status}
          </p>
        </div>
      </div>

      {totalSeverity > 0 && (
        <div className="mb-4">
          <h4 className="mb-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Severity Breakdown
          </h4>
          <div className="flex h-1.5 overflow-hidden rounded-full bg-gray-800">
            {Object.entries(summary).map(([severity, count]) => {
              if (typeof count !== "number" || count === 0) return null;
              const pct = (count / totalSeverity) * 100;
              return (
                <div
                  key={severity}
                  className={`${
                    severityColors[severity.toLowerCase()] || "bg-gray-500"
                  } h-full transition-all`}
                  style={{ width: `${pct}%` }}
                  title={`${severity}: ${count}`}
                />
              );
            })}
          </div>
          <div className="mt-2 flex flex-wrap gap-3">
            {Object.entries(summary).map(([severity, count]) => {
              if (typeof count !== "number" || count === 0) return null;
              const color = severityColors[severity.toLowerCase()] || "bg-gray-500";
              return (
                <span key={severity} className="flex items-center gap-1.5 text-xs">
                  <span className={`h-1.5 w-1.5 rounded-full ${color}`} />
                  <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                    {severity}
                  </span>
                  <span className="font-mono text-[10px] text-white">{count}</span>
                </span>
              );
            })}
          </div>
        </div>
      )}

      {isNonNumericSummary && (
        <div className="mb-4">
          <h4 className="mb-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Summary
          </h4>
          <div className="flex flex-wrap gap-2">
            {Object.entries(scanResult.summary).map(([severity, count]) => (
              <span
                key={severity}
                className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
                  badgeColors[severity.toLowerCase()] || badgeColors.info
                }`}
              >
                {severity}: {count}
              </span>
            ))}
          </div>
        </div>
      )}

      {scanResult.error_message && (
        <div className="rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4">
          <h4 className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-red-300">
            Error
          </h4>
          <p className="text-sm text-red-300/90">{scanResult.error_message}</p>
        </div>
      )}
    </motion.div>
  );
};

export default ScannerResultCard;
