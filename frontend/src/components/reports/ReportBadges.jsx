import { utils } from "../../services/api";

const SEVERITY_TONES = {
  critical: { dot: "bg-red-400", text: "border-red-500/25 bg-red-500/[0.07] text-red-300" },
  high: { dot: "bg-orange-400", text: "border-orange-500/25 bg-orange-500/[0.07] text-orange-300" },
  medium: { dot: "bg-brass-400", text: "border-brass-500/25 bg-brass-500/[0.07] text-brass-300" },
  low: { dot: "bg-blue-400", text: "border-blue-500/25 bg-blue-500/[0.07] text-blue-300" },
  info: { dot: "bg-gray-500", text: "border-gray-700 bg-gray-800/40 text-gray-400" },
};

export const SeverityBadge = ({ severity }) => {
  const key = severity?.toLowerCase() || "info";
  const tone = SEVERITY_TONES[key] || SEVERITY_TONES.info;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider ${tone.text}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} />
      {severity?.charAt(0).toUpperCase() + severity?.slice(1)}
    </span>
  );
};

export const StatusBadge = ({ status }) => {
  const colorClass = utils.getStatusColor(status);
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-1 font-mono text-[10px] uppercase tracking-wider ${colorClass}`}
    >
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
};
