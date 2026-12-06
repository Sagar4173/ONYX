import { motion } from "framer-motion";
import {
  RocketLaunchIcon,
  SparklesIcon,
  ClockIcon,
  CheckCircleIcon,
  ShieldCheckIcon,
  ExclamationCircleIcon,
  InformationCircleIcon,
  LightBulbIcon,
} from "@heroicons/react/24/outline";

const priorityColors = {
  immediate: {
    bg: "bg-red-500",
    border: "border-red-500/35",
    text: "text-red-300",
    chip: "border-red-500/30 bg-red-500/10 text-red-300",
    label: "Immediate",
  },
  short_term: {
    bg: "bg-orange-500",
    border: "border-orange-500/35",
    text: "text-orange-300",
    chip: "border-orange-500/30 bg-orange-500/10 text-orange-300",
    label: "Short-term",
  },
  medium_term: {
    bg: "bg-brass-400",
    border: "border-brass-500/35",
    text: "text-brass-300",
    chip: "border-brass-500/30 bg-brass-500/10 text-brass-300",
    label: "Medium-term",
  },
  long_term: {
    bg: "bg-blue-400",
    border: "border-blue-500/35",
    text: "text-blue-300",
    chip: "border-blue-500/30 bg-blue-500/10 text-blue-300",
    label: "Long-term",
  },
};

const PANEL = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-6";
const WELL = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-3";

const aiRemediationPlan = (aiAnalysis) => (
  <div className={PANEL}>
    <h4 className="mb-6 flex items-center gap-2 font-display text-xl text-white">
      <SparklesIcon className="h-5 w-5 text-brass-400" />
      AI-Generated Remediation Plan
    </h4>
    <div className="relative">
      <div className="absolute bottom-0 left-6 top-0 w-px bg-gray-800" />
      <div className="space-y-5">
        {aiAnalysis.remediation_roadmap.map((item, idx) => {
          const priority = priorityColors[item.priority] || priorityColors.medium_term;
          return (
            <div key={idx} className="relative pl-14">
              <div
                className={`absolute left-[18px] top-6 h-3 w-3 rounded-full border-2 border-[#0e1011] ${priority.bg}`}
              />
              <div className={`rounded-onyx border ${priority.border} bg-[#0b0c0d] p-5`}>
                <div className="mb-3 flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider ${priority.chip}`}
                  >
                    {priority.label}
                  </span>
                  {item.category && (
                    <span className="rounded border border-bronze-500/25 bg-bronze-500/[0.06] px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-bronze-300">
                      {item.category}
                    </span>
                  )}
                  {item.effort && (
                    <span className="rounded border border-gray-800 px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-gray-500">
                      {item.effort}
                    </span>
                  )}
                </div>
                <h5 className="mb-2 text-sm font-medium text-white">{item.action || item.title}</h5>
                <p className="mb-3 text-sm leading-relaxed text-gray-400">{item.description}</p>
                {item.impact && (
                  <div className="flex items-start gap-2 text-sm">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-green-400">
                      Impact
                    </span>
                    <span className="text-gray-300">{item.impact}</span>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  </div>
);

const staticTimeline = ({ getFilteredFindings }) => {
  const criticalHigh = getFilteredFindings().filter(
    (f) => f.severity === "critical" || f.severity === "high"
  );
  const medium = getFilteredFindings().filter((f) => f.severity === "medium");
  const lowInfo = getFilteredFindings().filter(
    (f) => f.severity === "low" || f.severity === "info"
  );

  const FindingList = ({ findings, icon: Icon, iconColor, emptyText }) => {
    const shown = findings.slice(0, 5);
    const remaining = findings.length - 5;

    return (
      <div className="space-y-2">
        {shown.map((finding, idx) => (
          <div key={idx} className="flex items-start gap-2 text-sm">
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconColor}`} />
            <span className="text-gray-300">{finding.title || finding.message}</span>
          </div>
        ))}
        {remaining > 0 && (
          <p className="pl-6 font-mono text-[10px] text-gray-600">+{remaining} more issues</p>
        )}
        {findings.length === 0 && (
          <div className="flex items-center gap-2 text-sm text-green-400">
            <CheckCircleIcon className="h-4 w-4" />
            {emptyText}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className={PANEL}>
      <h4 className="mb-6 flex items-center gap-2 font-display text-xl text-white">
        <ClockIcon className="h-5 w-5 text-brass-400" />
        Prioritized Remediation Timeline
      </h4>
      <div className="relative">
        <div className="absolute bottom-0 left-6 top-0 w-px bg-gray-800" />

        <div className="relative pb-8 pl-14">
          <div className="absolute left-[18px] top-6 h-3 w-3 rounded-full border-2 border-[#0e1011] bg-red-500" />
          <div className="rounded-onyx border border-red-500/30 bg-red-500/[0.03] p-5">
            <div className="mb-3 flex items-center gap-3">
              <span className="rounded border border-red-500/30 bg-red-500/10 px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-red-300">
                Immediate (0-48 hours)
              </span>
              <span className="font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Phase 1
              </span>
            </div>
            <h5 className="mb-3 text-sm font-medium text-white">
              Critical &amp; High Severity Issues
            </h5>
            <FindingList
              findings={criticalHigh}
              icon={ExclamationCircleIcon}
              iconColor={
                criticalHigh.some((f) => f.severity === "critical")
                  ? "text-red-300"
                  : "text-orange-300"
              }
              emptyText="No critical or high severity issues found"
            />
          </div>
        </div>

        <div className="relative pb-8 pl-14">
          <div className="absolute left-[18px] top-6 h-3 w-3 rounded-full border-2 border-[#0e1011] bg-brass-400" />
          <div className="rounded-onyx border border-brass-500/30 bg-brass-500/[0.03] p-5">
            <div className="mb-3 flex items-center gap-3">
              <span className="rounded border border-brass-500/30 bg-brass-500/10 px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-brass-300">
                Short-term (1-2 weeks)
              </span>
              <span className="font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Phase 2
              </span>
            </div>
            <h5 className="mb-3 text-sm font-medium text-white">Medium Severity Issues</h5>
            <FindingList
              findings={medium}
              icon={ExclamationCircleIcon}
              iconColor="text-brass-300"
              emptyText="No medium severity issues found"
            />
          </div>
        </div>

        <div className="relative pl-14">
          <div className="absolute left-[18px] top-6 h-3 w-3 rounded-full border-2 border-[#0e1011] bg-green-500" />
          <div className="rounded-onyx border border-green-500/30 bg-green-500/[0.03] p-5">
            <div className="mb-3 flex items-center gap-3">
              <span className="rounded border border-green-500/30 bg-green-500/10 px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-green-400">
                Long-term (1+ month)
              </span>
              <span className="font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Phase 3
              </span>
            </div>
            <h5 className="mb-3 text-sm font-medium text-white">Low Severity &amp; Improvements</h5>
            <FindingList
              findings={lowInfo}
              icon={InformationCircleIcon}
              iconColor="text-blue-300"
              emptyText="No low severity issues found"
            />
          </div>
        </div>
      </div>
    </div>
  );
};

const quickWins = (
  <div className={PANEL}>
    <h4 className="mb-4 flex items-center gap-2 font-display text-xl text-white">
      <SparklesIcon className="h-5 w-5 text-brass-400" />
      Quick Wins
    </h4>
    <div className="space-y-2.5">
      {[
        "Enable dependency vulnerability scanning in CI/CD",
        "Add security linting to pre-commit hooks",
        "Configure SAST tools for automated code review",
        "Implement secret scanning in repositories",
      ].map((item, idx) => (
        <div key={idx} className={`flex items-start gap-3 ${WELL}`}>
          <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-green-400" />
          <span className="text-sm text-gray-300">{item}</span>
        </div>
      ))}
    </div>
  </div>
);

const bestPractices = (
  <div className={PANEL}>
    <h4 className="mb-4 flex items-center gap-2 font-display text-xl text-white">
      <ShieldCheckIcon className="h-5 w-5 text-brass-400" />
      Security Best Practices
    </h4>
    <div className="space-y-2.5">
      {[
        "Implement least privilege access controls",
        "Enable multi-factor authentication (MFA)",
        "Conduct regular security training for developers",
        "Establish incident response procedures",
      ].map((item, idx) => (
        <div key={idx} className={`flex items-start gap-3 ${WELL}`}>
          <LightBulbIcon className="mt-0.5 h-4 w-4 shrink-0 text-brass-300" />
          <span className="text-sm text-gray-300">{item}</span>
        </div>
      ))}
    </div>
  </div>
);

const RemediationRoadmap = ({ aiAnalysis, getFilteredFindings }) => {
  const criticalHigh = getFilteredFindings().filter(
    (f) => f.severity === "critical" || f.severity === "high"
  );
  const medium = getFilteredFindings().filter((f) => f.severity === "medium");
  const lowInfo = getFilteredFindings().filter(
    (f) => f.severity === "low" || f.severity === "info"
  );

  return (
    <motion.div
      className="space-y-6"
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
        className={PANEL}
      >
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <h3 className="flex items-center gap-2 font-display text-2xl text-white">
              <RocketLaunchIcon className="h-6 w-6 text-brass-400" />
              Remediation Roadmap
            </h3>
            <p className="mt-1 text-sm text-gray-500">
              Prioritized action plan to resolve security vulnerabilities
            </p>
          </div>
          <div className="flex items-center gap-6">
            <div className="text-center">
              <div className="font-display text-2xl leading-none text-red-300">
                {criticalHigh.length}
              </div>
              <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Critical/High
              </div>
            </div>
            <div className="text-center">
              <div className="font-display text-2xl leading-none text-brass-300">
                {medium.length}
              </div>
              <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Medium
              </div>
            </div>
            <div className="text-center">
              <div className="font-display text-2xl leading-none text-blue-300">
                {lowInfo.length}
              </div>
              <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Low/Info
              </div>
            </div>
          </div>
        </div>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
      >
        {aiAnalysis?.remediation_roadmap?.length > 0
          ? aiRemediationPlan(aiAnalysis)
          : staticTimeline({ getFilteredFindings })}
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="grid grid-cols-1 gap-6 md:grid-cols-2"
      >
        {quickWins}
        {bestPractices}
      </motion.div>
    </motion.div>
  );
};

export default RemediationRoadmap;
