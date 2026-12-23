import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  CheckCircleIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  XCircleIcon,
  ArrowRightIcon,
  DocumentChartBarIcon,
} from "@heroicons/react/24/outline";
import { EmptyState } from "../../layouts";

const statusConfig = {
  completed: {
    icon: CheckCircleIcon,
    color: "text-emerald-400",
    bg: "bg-emerald-500/10",
    label: "Completed",
  },
  partial: {
    icon: ExclamationTriangleIcon,
    color: "text-amber-300",
    bg: "bg-amber-500/10",
    label: "Partial",
  },
  in_progress: {
    icon: ClockIcon,
    color: "text-brass-300",
    bg: "bg-brass-500/10",
    label: "Running",
  },
  running: { icon: ClockIcon, color: "text-brass-300", bg: "bg-brass-500/10", label: "Running" },
  failed: { icon: XCircleIcon, color: "text-red-400", bg: "bg-red-500/10", label: "Failed" },
  cancelled: {
    icon: XCircleIcon,
    color: "text-gray-400",
    bg: "bg-gray-500/10",
    label: "Cancelled",
  },
  pending: { icon: ClockIcon, color: "text-gray-400", bg: "bg-gray-500/10", label: "Pending" },
};

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.05 } },
};
const itemAnim = { hidden: { opacity: 0, x: -6 }, show: { opacity: 1, x: 0 } };

const RecentScanItem = ({ report, onClick }) => {
  const status = statusConfig[report.status] || statusConfig.pending;
  const StatusIcon = status.icon;
  const sev = report.findings_by_severity || {};
  const critical = sev.critical || 0;
  const high = sev.high || 0;
  const medium = sev.medium || 0;
  const low = sev.low || 0;
  const total = critical + high + medium + low;

  return (
    <motion.div
      variants={itemAnim}
      onClick={onClick}
      className="group flex cursor-pointer items-center gap-3 border-b border-gray-800/60 px-1 py-3 transition-colors last:border-b-0 hover:bg-white/[0.02] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
    >
      <StatusIcon className={`h-4 w-4 flex-shrink-0 ${status.color}`} aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <div className="mb-0.5 flex items-center gap-2">
          <h4 className="truncate text-[13px] font-medium text-gray-200 group-hover:text-white">
            {report.project_name || "Unknown Project"}
          </h4>
          {critical > 0 && (
            <span className="font-mono text-[10px] font-medium text-red-400">{critical} CRIT</span>
          )}
          {high > 0 && (
            <span className="font-mono text-[10px] font-medium text-orange-400">{high} HIGH</span>
          )}
        </div>
        <div className="flex items-center gap-2.5 font-mono text-[10px] text-gray-600">
          <span>{report.scan_type || "Security"} scan</span>
          <span className="h-2 w-px bg-gray-800" aria-hidden="true" />
          <span>{total} findings</span>
          <span className="h-2 w-px bg-gray-800" aria-hidden="true" />
          <span>{new Date(report.created_at).toLocaleDateString()}</span>
        </div>
      </div>
      <ArrowRightIcon
        className="h-3.5 w-3.5 flex-shrink-0 text-gray-700 transition-colors group-hover:text-brass-300"
        aria-hidden="true"
      />
    </motion.div>
  );
};

const RecentScans = ({ scans = [], isLoading, error, onRetry }) => {
  const navigate = useNavigate();

  if (isLoading) {
    return (
      <div className="space-y-px">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="skeleton h-[54px] rounded-none first:rounded-t last:rounded-b" />
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div className="py-6 text-center">
        <p className="mb-3 text-xs text-red-400">Failed to load recent scans</p>
        <button
          type="button"
          onClick={onRetry}
          className="text-[11px] text-brass-300 underline underline-offset-2 transition-colors hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          Try again
        </button>
      </div>
    );
  }

  if (!scans || scans.length === 0) {
    return (
      <EmptyState
        icon={DocumentChartBarIcon}
        title="No scans yet"
        description="Create a project to start scanning"
      />
    );
  }

  return (
    <motion.div variants={container} initial="hidden" animate="show">
      {scans.slice(0, 4).map((report) => (
        <RecentScanItem
          key={report.id || report._id}
          report={report}
          onClick={() => navigate(`/report/${report.id || report._id}`)}
        />
      ))}
    </motion.div>
  );
};

export default RecentScans;
