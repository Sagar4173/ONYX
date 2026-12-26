import { motion } from "framer-motion";
import { GlobeAltIcon } from "@heroicons/react/24/outline";
import { getPriorityColor, getStatusColor } from "./projectHelpers";
import { getCategoryLabel } from "../../utils/projectCategory";
import SecurityRadar from "./SecurityRadar";
import VulnerabilityMatrix from "./VulnerabilityMatrix";
import ActivityTimeline from "./ActivityTimeline";

const MODE_LABELS = {
  repository: "Repository Scan",
  live: "Live Application Scan",
  full_assessment: "Full Security Assessment",
};

const OverviewTab = ({ project, stats: statsProp, vulnCounts, events = [] }) => {
  const stats = statsProp || project.stats || {};
  const scanMode = project.scan_config?.scan_mode || (project.repository ? "repository" : "live");
  const liveTarget = scanMode === "repository" ? "" : project.scan_config?.dast_target_url || "";
  const radarData = [
    { label: "SAST", value: stats.sast_coverage || 0 },
    { label: "Secrets", value: stats.secrets_coverage || 0 },
    { label: "Dependencies", value: stats.deps_coverage || 0 },
    { label: "Container", value: stats.container_coverage || 0 },
    { label: "IaC", value: stats.iac_coverage || 0 },
    { label: "DAST", value: stats.dast_coverage || 0 },
  ];

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.06 } },
      }}
      className="grid grid-cols-1 gap-6 lg:grid-cols-3"
    >
      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="space-y-6 lg:col-span-2"
      >
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <p className="eyebrow">Scanner coverage</p>
              <h3 className="mt-1 font-display text-xl text-white">Attack surface</h3>
            </div>
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              latest scan coverage
            </span>
          </div>
          <div className="flex items-center justify-center rounded-onyx border border-gray-800/60 bg-[#0b0c0d] py-2">
            <SecurityRadar data={radarData} />
          </div>
        </div>
        <VulnerabilityMatrix vulnCounts={vulnCounts} />
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="space-y-6"
      >
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <p className="eyebrow">Record</p>
          <h3 className="mt-1 font-display text-xl text-white">Project Info</h3>
          <dl className="mt-5 space-y-3.5">
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Status
              </dt>
              <dd>
                <span
                  className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getStatusColor(project.status)}`}
                >
                  {project.status}
                </span>
              </dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Mode
              </dt>
              <dd className="text-sm text-gray-300">{MODE_LABELS[scanMode] || scanMode}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Priority
              </dt>
              <dd>
                <span
                  className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getPriorityColor(project.priority)}`}
                >
                  {project.priority}
                </span>
              </dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Category
              </dt>
              <dd className="text-sm capitalize text-gray-300">{getCategoryLabel(project)}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Created
              </dt>
              <dd className="font-mono text-xs text-gray-400">
                {new Date(project.created_at).toLocaleDateString()}
              </dd>
            </div>
          </dl>

          {project.repository?.url && (
            <div className="mt-5 border-t border-gray-800/80 pt-4">
              <div className="flex items-start gap-2">
                <GlobeAltIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-gray-600" />
                <div className="min-w-0">
                  <a
                    href={project.repository.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block break-all text-xs text-brass-300 transition-colors hover:text-brass-200"
                  >
                    {project.repository.url}
                  </a>
                  <p className="mt-1 font-mono text-[10px] text-gray-600">
                    Branch: {project.repository.branch || "main"}
                  </p>
                </div>
              </div>
            </div>
          )}
          {liveTarget && (
            <div className="mt-5 border-t border-gray-800/80 pt-4">
              <div className="flex items-start gap-2">
                <GlobeAltIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-gray-600" />
                <div className="min-w-0">
                  <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                    Authorized live target
                  </p>
                  <p className="mt-1 break-all text-xs text-brass-300">{liveTarget}</p>
                </div>
              </div>
            </div>
          )}
        </div>

        <ActivityTimeline events={events} />

        {stats.vulnerable_deps > 0 && (
          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
            <p className="eyebrow">Supply chain</p>
            <h3 className="mt-1 font-display text-xl text-white">Dependencies</h3>
            <div className="mt-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                  Vulnerable
                </span>
                <span className="font-display text-xl leading-none text-red-300">
                  {stats.vulnerable_deps}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                  Total packages
                </span>
                <span className="font-mono text-sm text-gray-300">{stats.total_deps || "—"}</span>
              </div>
            </div>
          </div>
        )}
      </motion.div>
    </motion.div>
  );
};

export default OverviewTab;
