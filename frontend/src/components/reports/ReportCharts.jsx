import { motion } from "framer-motion";
import { ShieldCheckIcon, FireIcon, ChartBarIcon } from "@heroicons/react/24/outline";

const SEVERITY_TONES = {
  critical: "#d06f66",
  high: "#d78a4e",
  medium: "#d3a747",
  low: "#719fb4",
  info: "#8b877c",
};

const getScoreTone = (score) => {
  if (score >= 80) return "#5daf78";
  if (score >= 50) return "#d3a747";
  return "#d06f66";
};

const getRiskTone = (risk) => {
  switch (risk) {
    case "critical":
      return { border: "border-red-500/50", text: "text-red-300" };
    case "high":
      return { border: "border-orange-500/50", text: "text-orange-300" };
    case "medium":
      return { border: "border-brass-500/50", text: "text-brass-300" };
    default:
      return { border: "border-green-500/50", text: "text-green-400" };
  }
};

const panel = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-5";

export const ReportCharts = ({ report, aiAnalysis }) => {
  const totalFindings = report?.total_findings ?? report?.summary?.total_findings ?? 0;
  const findingsBySeverity =
    report?.findings_by_severity ?? report?.summary?.findings_by_severity ?? {};
  return (
    <motion.div
      className="space-y-6"
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.06 } },
      }}
    >
      {report && (
        <motion.div
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <div className={panel}>
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/[0.06]">
                <ShieldCheckIcon className="h-5 w-5 text-brass-300" />
              </div>
              <div>
                <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                  Total findings
                </p>
                <p className="font-display text-2xl leading-none text-white">{totalFindings}</p>
              </div>
            </div>
          </div>

          {Object.entries(findingsBySeverity).map(([severity, count]) => (
            <div key={severity} className={panel}>
              <div className="flex items-center gap-3">
                <div
                  className="flex h-9 w-9 items-center justify-center rounded-onyx border"
                  style={{
                    borderColor: `${SEVERITY_TONES[severity] || "#8b877c"}40`,
                    backgroundColor: `${SEVERITY_TONES[severity] || "#8b877c"}10`,
                  }}
                >
                  <FireIcon
                    className="h-5 w-5"
                    style={{ color: SEVERITY_TONES[severity] || "#8b877c" }}
                  />
                </div>
                <div>
                  <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                    {severity}
                  </p>
                  <p className="font-display text-2xl leading-none text-white">{count}</p>
                </div>
              </div>
            </div>
          ))}
        </motion.div>
      )}

      {aiAnalysis && (
        <>
          <motion.div
            variants={{
              hidden: { opacity: 0, y: 10 },
              visible: { opacity: 1, y: 0 },
            }}
            className="grid grid-cols-1 gap-4 md:grid-cols-3"
          >
            <div className={`${panel} text-center`}>
              <p className="eyebrow">Security score</p>
              <div className="relative mt-3 inline-flex items-center justify-center">
                <svg className="h-24 w-24 -rotate-90" aria-hidden="true">
                  <circle
                    cx="48"
                    cy="48"
                    r="40"
                    stroke="rgba(244, 241, 234, 0.08)"
                    strokeWidth="6"
                    fill="transparent"
                  />
                  <circle
                    cx="48"
                    cy="48"
                    r="40"
                    stroke={getScoreTone(aiAnalysis.security_score || 0)}
                    strokeWidth="6"
                    fill="transparent"
                    strokeDasharray={`${(aiAnalysis.security_score || 0) * 2.51} 251`}
                    strokeLinecap="round"
                  />
                </svg>
                <span className="absolute font-display text-3xl leading-none text-white">
                  {aiAnalysis.security_score || "N/A"}
                </span>
              </div>
              <p className="mt-2 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                out of 100
              </p>
            </div>

            <div className={`${panel} text-center`}>
              <p className="eyebrow">Risk level</p>
              <div className="mt-3 flex justify-center">
                <div
                  className={`flex h-24 w-24 items-center justify-center rounded-full border-2 ${
                    getRiskTone(aiAnalysis.risk_level).border
                  }`}
                >
                  <span
                    className={`font-mono text-sm uppercase tracking-wider ${
                      getRiskTone(aiAnalysis.risk_level).text
                    }`}
                  >
                    {aiAnalysis.risk_level || "Unknown"}
                  </span>
                </div>
              </div>
              {aiAnalysis.risk_score && (
                <p className="mt-2 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                  Risk score {aiAnalysis.risk_score}
                </p>
              )}
            </div>
          </motion.div>

          {aiAnalysis.threat_categories && Object.keys(aiAnalysis.threat_categories).length > 0 && (
            <motion.div
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
              className={panel}
            >
              <h3 className="mb-4 flex items-center font-display text-xl text-white">
                <ChartBarIcon className="mr-2 h-5 w-5 text-brass-400" />
                Threat Categories
              </h3>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                {Object.entries(aiAnalysis.threat_categories).map(([category, count]) => (
                  <div
                    key={category}
                    className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4 text-center"
                  >
                    <p className="font-display text-2xl leading-none text-white">{count}</p>
                    <p className="mt-1.5 font-mono text-[9px] uppercase tracking-wider text-gray-500">
                      {category.replace(/_/g, " ")}
                    </p>
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </>
      )}
    </motion.div>
  );
};
