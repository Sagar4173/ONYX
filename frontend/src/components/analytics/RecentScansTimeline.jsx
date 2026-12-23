import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  XCircleIcon,
  ArrowPathIcon,
  ClockIcon,
} from "@heroicons/react/24/outline";
import { EmptyState } from "../../layouts";

const statusConfig = {
  completed: {
    icon: CheckCircleIcon,
    bg: "border-green-500/20 bg-green-500/[0.07]",
    color: "text-green-400",
  },
  partial: {
    icon: ExclamationTriangleIcon,
    bg: "border-amber-500/20 bg-amber-500/[0.07]",
    color: "text-amber-300",
  },
  failed: {
    icon: XCircleIcon,
    bg: "border-red-500/20 bg-red-500/[0.07]",
    color: "text-red-400",
  },
  pending: {
    icon: ArrowPathIcon,
    bg: "border-brass-500/20 bg-brass-500/[0.07]",
    color: "text-brass-300",
  },
};

const RecentScansTimeline = ({ scans = [] }) => {
  if (scans.length === 0) {
    return (
      <EmptyState
        icon={ClockIcon}
        title="No Recent Scans"
        description="Start a security scan to see activity here"
      />
    );
  }

  return (
    <motion.div
      className="custom-scrollbar max-h-96 space-y-2.5 overflow-y-auto pr-2"
      initial="hidden"
      animate="show"
      variants={{ hidden: {}, show: { transition: { staggerChildren: 0.04 } } }}
    >
      {scans.map((scan) => {
        const cfg = statusConfig[scan.status] || statusConfig.pending;
        const Icon = cfg.icon;
        return (
          <motion.div
            key={scan.id}
            variants={{
              hidden: { opacity: 0, x: -20 },
              show: { opacity: 1, x: 0 },
            }}
          >
            <Link
              to={`/report/${scan.id}`}
              className="group flex items-start gap-3 rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-3.5 transition-colors hover:border-gray-700 hover:bg-white/[0.02]"
            >
              <div className="flex flex-shrink-0 items-start pt-0.5">
                <div className={`rounded-onyx border p-2 ${cfg.bg}`}>
                  <Icon className={`h-4 w-4 ${cfg.color}`} />
                </div>
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-white transition-colors group-hover:text-brass-200">
                  {scan.project_name || scan.repository_url || "Unknown Project"}
                </p>
                <div className="mt-1 flex items-center gap-2">
                  <span
                    className={`rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${cfg.bg} ${cfg.color}`}
                  >
                    {scan.status}
                  </span>
                  <span className="text-xs text-gray-500">
                    {scan.total_findings || scan.findings_count || 0} findings
                  </span>
                </div>
              </div>
              <div className="flex-shrink-0 text-right">
                <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                  {new Date(scan.created_at).toLocaleDateString()}
                </span>
                <p className="mt-1 font-mono text-[10px] text-gray-600">
                  {new Date(scan.created_at).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </p>
              </div>
            </Link>
          </motion.div>
        );
      })}
    </motion.div>
  );
};

export default RecentScansTimeline;
