import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { Badge } from "../ui/StyleComponents";

const scanTypeTones = {
  sast: "border-brass-500/30 bg-brass-500/[0.07] text-brass-300",
  secrets: "border-bronze-500/30 bg-bronze-500/[0.07] text-bronze-300",
  dependency: "border-amber-500/30 bg-amber-500/[0.07] text-amber-300",
  container: "border-green-500/30 bg-green-500/[0.07] text-green-400",
  iac: "border-blue-500/30 bg-blue-500/[0.07] text-blue-300",
  dast: "border-red-500/30 bg-red-500/[0.07] text-red-300",
};

const getScoreTone = (score) => {
  if (score >= 80) return { stroke: "#5daf78", text: "text-green-400" };
  if (score >= 60) return { stroke: "#d3a747", text: "text-brass-300" };
  return { stroke: "#d06f66", text: "text-red-300" };
};

const MiniDonut = ({ score, size = 64 }) => {
  const value = Math.max(0, Math.min(100, Number(score) || 0));
  const tone = getScoreTone(value);
  const radius = (size - 12) / 2;
  const circumference = 2 * Math.PI * radius;

  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(244, 241, 234, 0.08)"
          strokeWidth="5"
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={tone.stroke}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={`${(value / 100) * circumference} ${circumference}`}
        />
      </svg>
      <span
        className={`absolute inset-0 flex items-center justify-center font-display text-lg leading-none ${tone.text}`}
      >
        {Math.round(value)}
      </span>
    </div>
  );
};

const itemAnim = { hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } };

const ReportGridCard = ({ report }) => {
  const navigate = useNavigate();
  const sev = report.findings_by_severity || {};
  const critical = sev.critical || 0;
  const high = sev.high || 0;
  const medium = sev.medium || 0;
  const total = critical + high + medium + (sev.low || 0);
  const scanType = report.scan_type || report.type || "sast";
  const typeTone = scanTypeTones[scanType] || scanTypeTones.sast;
  const scoreTone = getScoreTone(report.security_score || 0);

  return (
    <motion.div
      variants={itemAnim}
      onClick={() => navigate(`/report/${report.id}`)}
      className="group cursor-pointer rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 transition-colors hover:border-gray-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "Enter") navigate(`/report/${report.id}`);
      }}
    >
      <div className="mb-4 flex items-center justify-between">
        <MiniDonut score={report.security_score || 0} size={64} />
        <div className="flex flex-col items-end gap-1.5">
          <span
            className={`rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider ${typeTone}`}
          >
            {scanType}
          </span>
          <span className={`font-mono text-[10px] ${scoreTone.text}`}>
            Score {report.security_score ?? "—"}
          </span>
        </div>
      </div>
      <h3 className="mb-1 truncate font-display text-xl leading-tight text-white">
        {report.project_name || "Untitled"}
      </h3>
      {report.created_at && (
        <p className="mb-3 font-mono text-[10px] uppercase tracking-wider text-gray-600">
          {new Date(report.created_at).toLocaleDateString()}
        </p>
      )}
      <div className="flex items-center justify-between border-t border-gray-800/70 pt-3">
        <div className="flex items-center gap-1.5">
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
          {total === 0 && (
            <Badge variant="success" size="xs">
              Clean
            </Badge>
          )}
        </div>
        <span className="font-mono text-[10px] uppercase tracking-wider text-gray-600">
          {total} findings
        </span>
      </div>
    </motion.div>
  );
};

export default ReportGridCard;
