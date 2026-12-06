import { motion } from "framer-motion";
import { SeverityBadge } from "./ReportBadges";
import {
  ClockIcon,
  CodeBracketIcon as CodeIcon,
  ShieldCheckIcon,
  FireIcon,
} from "@heroicons/react/24/outline";

const StatusBadgeInline = ({ status, utils }) => {
  const colorClass = utils.getStatusColor(status);
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-1 font-mono text-[10px] uppercase tracking-wider ${colorClass}`}
    >
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
};

const SEVERITY_TONES = {
  critical: { icon: "border-red-500/25 bg-red-500/[0.07]", text: "text-red-300" },
  high: { icon: "border-orange-500/25 bg-orange-500/[0.07]", text: "text-orange-300" },
  medium: { icon: "border-brass-500/25 bg-brass-500/[0.07]", text: "text-brass-300" },
  low: { icon: "border-blue-500/25 bg-blue-500/[0.07]", text: "text-blue-300" },
  info: { icon: "border-gray-700 bg-gray-800/40", text: "text-gray-400" },
};

const severityTone = (severity) => SEVERITY_TONES[severity?.toLowerCase()] || SEVERITY_TONES.info;

export const ReportSummary = ({ report, utils }) => {
  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.06 } },
      }}
    >
      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-8 rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 print:border print:border-gray-200 print:bg-white print:shadow-none"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4 text-xs text-gray-500 print:text-gray-600">
            <div className="flex items-center gap-1.5">
              <ClockIcon className="h-3.5 w-3.5" />
              {utils.formatDate(report.created_at)}
            </div>
            <div className="flex items-center gap-1.5">
              <CodeIcon className="h-3.5 w-3.5" />
              {report.git_metadata?.repository_url}
            </div>
            <span className="rounded border border-gray-800 bg-[#0b0c0d] px-2 py-0.5 font-mono text-[10px] text-gray-500 print:bg-gray-200 print:text-gray-700">
              {report.git_metadata?.branch || "main"}
            </span>
          </div>
          <div className="text-right">
            <StatusBadgeInline status={report.status} utils={utils} />
            <div className="mt-1.5 font-mono text-[10px] uppercase tracking-wider text-gray-600 print:text-gray-600">
              Scan {report.scan_id}
            </div>
            {report.duration_seconds && (
              <div className="font-mono text-[10px] text-gray-600 print:text-gray-600">
                {Math.round(report.duration_seconds)}s duration
              </div>
            )}
          </div>
        </div>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="space-y-6"
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/[0.06]">
                <ShieldCheckIcon className="h-5 w-5 text-brass-300" />
              </div>
              <div>
                <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                  Total Findings
                </p>
                <p className="font-display text-2xl leading-none text-white">
                  {report.total_findings || 0}
                </p>
              </div>
            </div>
          </div>
          {Object.entries(report.findings_by_severity || {}).map(([severity, count]) => {
            const tone = severityTone(severity);
            return (
              <div
                key={severity}
                className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5"
              >
                <div className="flex items-center gap-3">
                  <div
                    className={`flex h-9 w-9 items-center justify-center rounded-onyx border ${tone.icon}`}
                  >
                    <FireIcon className={`h-5 w-5 ${tone.text}`} />
                  </div>
                  <div>
                    <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                      {severity}
                    </p>
                    <p className="font-display text-2xl leading-none text-white">{count}</p>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
          className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
        >
          <h3 className="mb-4 font-display text-xl text-white">Severity Breakdown</h3>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {["critical", "high", "medium", "low", "info"].map((severity) => {
              const count = report.findings_by_severity?.[severity] || 0;
              const total =
                Object.values(report.findings_by_severity || {}).reduce((a, b) => a + b, 0) || 1;
              const percentage = Math.round((count / total) * 100);
              return (
                <div
                  key={severity}
                  className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-3 text-center"
                >
                  <SeverityBadge severity={severity} />
                  <div className="mt-2 font-display text-xl leading-none text-white">{count}</div>
                  <div className="mt-1 font-mono text-[9px] text-gray-600">{percentage}%</div>
                </div>
              );
            })}
          </div>
        </motion.div>
      </motion.div>
    </motion.div>
  );
};
