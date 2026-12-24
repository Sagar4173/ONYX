import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  CheckCircleIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import { Badge } from "../ui/StyleComponents";

const statusConfig = {
  completed: {
    icon: CheckCircleIcon,
    color: "text-green-400",
    bg: "border-green-500/25 bg-green-500/[0.06]",
    label: "Completed",
  },
  partial: {
    icon: ExclamationTriangleIcon,
    color: "text-amber-300",
    bg: "border-amber-500/25 bg-amber-500/[0.06]",
    label: "Partial",
  },
  running: {
    icon: ClockIcon,
    color: "text-brass-300",
    bg: "border-brass-500/25 bg-brass-500/[0.06]",
    label: "Running",
  },
  in_progress: {
    icon: ClockIcon,
    color: "text-brass-300",
    bg: "border-brass-500/25 bg-brass-500/[0.06]",
    label: "Running",
  },
  pending: {
    icon: ClockIcon,
    color: "text-amber-300",
    bg: "border-amber-500/25 bg-amber-500/[0.06]",
    label: "Pending",
  },
  failed: {
    icon: XCircleIcon,
    color: "text-red-300",
    bg: "border-red-500/25 bg-red-500/[0.06]",
    label: "Failed",
  },
  cancelled: {
    icon: XCircleIcon,
    color: "text-gray-500",
    bg: "border-gray-700 bg-gray-800/40",
    label: "Cancelled",
  },
};

const scanTypeTones = {
  sast: "border-brass-500/30 bg-brass-500/[0.07] text-brass-300",
  secrets: "border-bronze-500/30 bg-bronze-500/[0.07] text-bronze-300",
  dependency: "border-amber-500/30 bg-amber-500/[0.07] text-amber-300",
  container: "border-green-500/30 bg-green-500/[0.07] text-green-400",
  iac: "border-blue-500/30 bg-blue-500/[0.07] text-blue-300",
  dast: "border-red-500/30 bg-red-500/[0.07] text-red-300",
};

const itemAnim = { hidden: { opacity: 0, y: 6 }, show: { opacity: 1, y: 0 } };

const ScanTypeBadge = ({ type }) => {
  const tone = scanTypeTones[type] || scanTypeTones.sast;
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider ${tone}`}
    >
      {(type || "sast").toUpperCase()}
    </span>
  );
};

const ReportListItem = ({ report }) => {
  const navigate = useNavigate();
  const status = statusConfig[report.status] || statusConfig.pending;
  const StatusIcon = status.icon;
  const sev = report.findings_by_severity || {};
  const critical = sev.critical || 0;
  const high = sev.high || 0;
  const medium = sev.medium || 0;
  const low = sev.low || 0;
  const info = sev.info || 0;
  const total = report.total_findings ?? critical + high + medium + low + info;
  const scanType = report.scan_types?.[0] || report.scan_type || report.type;

  const scoreTone =
    report.security_score >= 80
      ? "text-green-400"
      : report.security_score >= 60
        ? "text-brass-300"
        : "text-red-300";

  return (
    <motion.div
      variants={itemAnim}
      onClick={() => navigate(`/report/${report.id}`)}
      className="group relative flex cursor-pointer items-center gap-4 overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011] p-4 transition-colors hover:border-gray-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "Enter") navigate(`/report/${report.id}`);
      }}
    >
      <div
        className={`absolute bottom-0 left-0 top-0 w-0.5 ${
          critical > 0
            ? "bg-red-400"
            : high > 0
              ? "bg-orange-400"
              : medium > 0
                ? "bg-brass-400"
                : "bg-transparent"
        }`}
      />
      <div
        className={`flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-onyx border ${status.bg}`}
      >
        <StatusIcon className={`h-5 w-5 ${status.color}`} />
      </div>
      <div className="min-w-0 flex-1">
        <div className="mb-1 flex flex-wrap items-center gap-2">
          <h3 className="truncate text-sm font-medium text-white">
            {report.project_name ||
              report.repository_url?.replace(/^https?:\/\//, "") ||
              "Untitled"}
          </h3>
          <ScanTypeBadge type={scanType} />
          {report.security_score != null && (
            <span className={`font-mono text-[10px] ${scoreTone}`}>{report.security_score}</span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-3 font-mono text-[10px] uppercase tracking-wider text-gray-600">
          <span className="flex items-center gap-1.5">
            <StatusIcon className={`h-3 w-3 ${status.color}`} />
            {status.label}
          </span>
          {report.created_at && <span>{new Date(report.created_at).toLocaleDateString()}</span>}
          {total > 0 && <span>{total} findings</span>}
        </div>
      </div>
      <div className="flex flex-shrink-0 items-center gap-1">
        {critical > 0 && (
          <Badge variant="critical" size="xs">
            {critical}
          </Badge>
        )}
        {high > 0 && (
          <Badge variant="high" size="xs">
            {high}
          </Badge>
        )}
        {medium > 0 && (
          <Badge variant="medium" size="xs">
            {medium}
          </Badge>
        )}
        {low > 0 && (
          <Badge variant="low" size="xs">
            {low}
          </Badge>
        )}
        {total === 0 && (
          <Badge variant="success" size="xs">
            Clean
          </Badge>
        )}
      </div>
    </motion.div>
  );
};

export default ReportListItem;
