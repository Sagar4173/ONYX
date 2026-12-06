import { motion } from "framer-motion";
import {
  SparklesIcon,
  ExclamationTriangleIcon,
  FireIcon,
  LightBulbIcon,
  CheckCircleIcon,
  CodeBracketIcon as CodeIcon,
  DocumentTextIcon,
  ChartBarIcon,
  BoltIcon,
  ClockIcon,
} from "@heroicons/react/24/outline";

const riskKey = (level) => (level ? String(level).toLowerCase() : "low");

const RISK_TONES = {
  critical: { ring: "border-red-500/40", text: "text-red-300", bg: "bg-red-500/[0.06]" },
  high: { ring: "border-orange-500/40", text: "text-orange-300", bg: "bg-orange-500/[0.06]" },
  medium: { ring: "border-brass-500/40", text: "text-brass-300", bg: "bg-brass-500/[0.06]" },
  low: { ring: "border-green-500/40", text: "text-green-400", bg: "bg-green-500/[0.06]" },
};

const getRiskTone = (level) => RISK_TONES[riskKey(level)] || RISK_TONES.low;

const getScoreTone = (score) => {
  if (score >= 80) return "text-green-400";
  if (score >= 50) return "text-brass-300";
  return "text-red-300";
};

const getScoreStroke = (score) => {
  if (score >= 80) return "#5daf78";
  if (score >= 50) return "#d3a747";
  return "#d06f66";
};

const Panel = ({ icon: Icon, title, iconTone = "text-brass-300", children, className = "" }) => (
  <div className={`rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 ${className}`}>
    <h3 className="mb-4 flex items-center font-display text-xl text-white">
      <Icon className={`mr-2 h-5 w-5 ${iconTone}`} />
      {title}
    </h3>
    {children}
  </div>
);

const phaseTone = (priority) => {
  switch (riskKey(priority)) {
    case "critical":
      return {
        header: "border-red-500/20 bg-red-500/[0.05]",
        badge: "border-red-500/30 bg-red-500/10 text-red-300",
      };
    case "high":
      return {
        header: "border-orange-500/20 bg-orange-500/[0.05]",
        badge: "border-orange-500/30 bg-orange-500/10 text-orange-300",
      };
    case "medium":
      return {
        header: "border-brass-500/20 bg-brass-500/[0.05]",
        badge: "border-brass-500/30 bg-brass-500/10 text-brass-300",
      };
    default:
      return {
        header: "border-green-500/20 bg-green-500/[0.05]",
        badge: "border-green-500/30 bg-green-500/10 text-green-400",
      };
  }
};

export const AISection = ({ aiAnalysis, aiLoading, aiError }) => {
  return (
    <div className="space-y-6">
      {aiLoading ? (
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-10 text-center">
          <div className="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Loading AI analysis
          </p>
        </div>
      ) : aiAnalysis && aiAnalysis.has_analysis ? (
        <motion.div
          initial="hidden"
          animate="visible"
          variants={{
            visible: { transition: { staggerChildren: 0.05 } },
          }}
          className="space-y-6"
        >
          {/* Security score dials */}
          <motion.div
            variants={{
              hidden: { opacity: 0, y: 10 },
              visible: { opacity: 1, y: 0 },
            }}
            className="grid grid-cols-1 gap-4 md:grid-cols-3"
          >
            <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 text-center">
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
                    stroke={getScoreStroke(aiAnalysis.security_score || 0)}
                    strokeWidth="6"
                    fill="transparent"
                    strokeDasharray={`${(aiAnalysis.security_score || 0) * 2.51} 251`}
                    strokeLinecap="round"
                  />
                </svg>
                <span
                  className={`absolute font-display text-3xl leading-none ${getScoreTone(
                    aiAnalysis.security_score || 0
                  )}`}
                >
                  {aiAnalysis.security_score || "N/A"}
                </span>
              </div>
              <p className="mt-2 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                out of 100
              </p>
            </div>

            <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 text-center">
              <p className="eyebrow">Risk level</p>
              <div className="mt-3 flex justify-center">
                <div
                  className={`flex h-24 w-24 items-center justify-center rounded-full border-2 ${
                    getRiskTone(aiAnalysis.risk_level).ring
                  } ${getRiskTone(aiAnalysis.risk_level).bg}`}
                >
                  <span
                    className={`font-mono text-sm uppercase tracking-wider ${
                      getRiskTone(aiAnalysis.risk_level).text
                    }`}
                  >
                    {aiAnalysis.risk_level || "N/A"}
                  </span>
                </div>
              </div>
              <p className="mt-2 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Risk score {aiAnalysis.risk_score || "N/A"}/100
              </p>
            </div>

            <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 text-center">
              <p className="eyebrow">Estimated fix time</p>
              <div className="mx-auto mt-3 flex h-24 w-24 items-center justify-center rounded-full border border-brass-500/30 bg-brass-500/[0.05]">
                <ClockIcon className="h-10 w-10 text-brass-300" />
              </div>
              <p className="mt-2 text-sm font-medium text-white">
                {aiAnalysis.estimated_fix_time || "N/A"}
              </p>
            </div>
          </motion.div>

          {aiAnalysis.executive_summary && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={SparklesIcon} title="Executive summary">
                <p className="whitespace-pre-line text-sm leading-relaxed text-gray-300">
                  {aiAnalysis.executive_summary}
                </p>
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.overall_risk_assessment && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel
                icon={ExclamationTriangleIcon}
                title="Risk assessment"
                iconTone="text-amber-300"
              >
                <p className="text-sm leading-relaxed text-gray-300">
                  {aiAnalysis.overall_risk_assessment}
                </p>
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.priority_findings?.length > 0 && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={FireIcon} title="Priority findings" iconTone="text-red-300">
                <ul className="space-y-3">
                  {aiAnalysis.priority_findings.map((finding, index) => (
                    <li key={index} className="flex items-start">
                      <span className="mr-3 mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-red-500/30 bg-red-500/10 font-mono text-[10px] text-red-300">
                        {index + 1}
                      </span>
                      <span className="text-sm leading-relaxed text-gray-300">{finding}</span>
                    </li>
                  ))}
                </ul>
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.priority_recommendations?.length > 0 && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={LightBulbIcon} title="Recommendations" iconTone="text-brass-300">
                <ul className="space-y-3">
                  {aiAnalysis.priority_recommendations.map((recommendation, index) => (
                    <li key={index} className="flex items-start">
                      <CheckCircleIcon className="mr-3 mt-0.5 h-5 w-5 shrink-0 text-green-400" />
                      <span className="text-sm leading-relaxed text-gray-300">
                        {recommendation}
                      </span>
                    </li>
                  ))}
                </ul>
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.secure_code_examples &&
            Object.keys(aiAnalysis.secure_code_examples).length > 0 && (
              <motion.div
                variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}
              >
                <Panel icon={CodeIcon} title="Secure code examples" iconTone="text-green-400">
                  <div className="space-y-4">
                    {Object.entries(aiAnalysis.secure_code_examples).map(
                      ([key, example], index) => (
                        <div
                          key={index}
                          className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4"
                        >
                          <h4 className="mb-2 font-mono text-[10px] uppercase tracking-wider text-gray-500">
                            {key}
                          </h4>
                          <pre className="overflow-x-auto font-mono text-xs leading-relaxed text-green-300">
                            <code>{example}</code>
                          </pre>
                        </div>
                      )
                    )}
                  </div>
                </Panel>
              </motion.div>
            )}

          {aiAnalysis.compliance_impact && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={DocumentTextIcon} title="Compliance impact" iconTone="text-bronze-300">
                {typeof aiAnalysis.compliance_impact === "string" ? (
                  <p className="text-sm leading-relaxed text-gray-300">
                    {aiAnalysis.compliance_impact}
                  </p>
                ) : (
                  <div className="space-y-4">
                    {aiAnalysis.compliance_impact.overall_impact && (
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                          Overall impact
                        </span>
                        <span
                          className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
                            aiAnalysis.compliance_impact.overall_impact
                              .toLowerCase()
                              .includes("high")
                              ? "border-red-500/30 bg-red-500/10 text-red-300"
                              : aiAnalysis.compliance_impact.overall_impact
                                    .toLowerCase()
                                    .includes("medium")
                                ? "border-brass-500/30 bg-brass-500/10 text-brass-300"
                                : "border-green-500/30 bg-green-500/10 text-green-400"
                          }`}
                        >
                          {aiAnalysis.compliance_impact.overall_impact}
                        </span>
                      </div>
                    )}
                    {aiAnalysis.compliance_impact.frameworks_affected && (
                      <div>
                        <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                          Frameworks affected
                        </span>
                        <p className="mt-1 text-sm text-gray-300">
                          {aiAnalysis.compliance_impact.frameworks_affected}
                        </p>
                      </div>
                    )}
                    {aiAnalysis.compliance_impact.analysis && (
                      <div>
                        <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                          Analysis
                        </span>
                        <p className="mt-1 text-sm leading-relaxed text-gray-300">
                          {aiAnalysis.compliance_impact.analysis}
                        </p>
                      </div>
                    )}
                    {aiAnalysis.compliance_impact.required_actions && (
                      <div>
                        <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                          Required actions
                        </span>
                        <p className="mt-1 text-sm text-gray-300">
                          {aiAnalysis.compliance_impact.required_actions}
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.threat_categories && Object.keys(aiAnalysis.threat_categories).length > 0 && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={ChartBarIcon} title="Threat categories" iconTone="text-orange-300">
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
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.attack_vectors?.length > 0 && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={BoltIcon} title="Potential attack vectors" iconTone="text-red-300">
                <div className="space-y-3">
                  {aiAnalysis.attack_vectors.map((vector, index) => (
                    <div
                      key={index}
                      className="flex items-start rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-3"
                    >
                      <ExclamationTriangleIcon className="mr-3 mt-0.5 h-4 w-4 shrink-0 text-red-300" />
                      <span className="text-sm leading-relaxed text-gray-300">{vector}</span>
                    </div>
                  ))}
                </div>
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.remediation_roadmap?.length > 0 && (
            <motion.div variants={{ hidden: { opacity: 0, y: 10 }, visible: { opacity: 1, y: 0 } }}>
              <Panel icon={DocumentTextIcon} title="Remediation roadmap" iconTone="text-green-400">
                <div className="space-y-3">
                  {aiAnalysis.remediation_roadmap.map((phase, index) => {
                    const tone = phaseTone(phase.priority);
                    return (
                      <div
                        key={index}
                        className="overflow-hidden rounded-onyx border border-gray-800/70"
                      >
                        <div
                          className={`flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 ${tone.header}`}
                        >
                          <div className="flex items-center gap-3">
                            <span
                              className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${tone.badge}`}
                            >
                              Phase {phase.phase}
                            </span>
                            <span className="text-sm font-medium text-white">{phase.title}</span>
                          </div>
                          <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                            {phase.timeline}
                          </span>
                        </div>
                        <div className="bg-[#0b0c0d] p-4">
                          <ul className="space-y-2">
                            {phase.tasks?.map((task, taskIndex) => (
                              <li key={taskIndex} className="flex items-start">
                                <CheckCircleIcon className="mr-2 mt-0.5 h-4 w-4 shrink-0 text-gray-600" />
                                <span className="text-sm text-gray-400">{task}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </Panel>
            </motion.div>
          )}

          {aiAnalysis.model_used && (
            <motion.div
              variants={{ hidden: { opacity: 0, y: 6 }, visible: { opacity: 1, y: 0 } }}
              className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] px-4 py-3 text-center"
            >
              <p className="font-mono text-[10px] uppercase tracking-wider text-gray-600">
                Analysis generated by{" "}
                <span className="text-brass-300">{aiAnalysis.model_used}</span>
                {aiAnalysis.generated_at &&
                  ` on ${new Date(aiAnalysis.generated_at).toLocaleString()}`}
              </p>
            </motion.div>
          )}
        </motion.div>
      ) : (
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-10 text-center">
          <SparklesIcon className="mx-auto mb-4 h-12 w-12 text-gray-600" />
          <h3 className="mb-2 font-display text-xl text-white">AI Analysis Not Available</h3>
          <p className="mb-4 text-sm text-gray-500">
            {aiError
              ? "Failed to load AI analysis. Please try again later."
              : "AI analysis has not been generated for this report yet."}
          </p>
          <p className="text-xs leading-relaxed text-gray-600">
            AI analysis is automatically generated when a scan completes. If you're seeing this
            message, the analysis may still be processing or may not have been triggered.
          </p>
        </div>
      )}
    </div>
  );
};
