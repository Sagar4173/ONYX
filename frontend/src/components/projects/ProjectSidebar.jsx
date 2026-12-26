import { motion } from "framer-motion";
import { PencilIcon, TrashIcon, GlobeAltIcon } from "@heroicons/react/24/outline";
import { getPriorityColor, getStatusColor } from "./projectHelpers";
import SecurityScoreGlobe from "./SecurityScoreGlobe";
import { normalizeProjectScanners, PROJECT_SCANNER_OPTION_MAP } from "../../utils/scanTypes";
import { getCategoryLabel } from "../../utils/projectCategory";

const ProjectSidebar = ({ project, vulnCounts, securityScore, isScanActive, onEdit, onDelete }) => {
  const scanners = normalizeProjectScanners(project.scan_config?.enabled_scanners);
  const severityCells = [
    {
      key: "critical",
      label: "Critical",
      value: vulnCounts.critical,
      tone: "border-red-500/25 bg-red-500/[0.06] text-red-300",
    },
    {
      key: "high",
      label: "High",
      value: vulnCounts.high,
      tone: "border-orange-500/25 bg-orange-500/[0.06] text-orange-300",
    },
    {
      key: "medium",
      label: "Medium",
      value: vulnCounts.medium,
      tone: "border-brass-500/25 bg-brass-500/[0.06] text-brass-300",
    },
    {
      key: "low",
      label: "Low",
      value: vulnCounts.low,
      tone: "border-blue-500/20 bg-blue-500/[0.05] text-blue-300",
    },
  ];

  return (
    <motion.aside
      className="w-full flex-shrink-0 space-y-6 border-b border-gray-800/80 bg-[#0e1011] p-6 xl:sticky xl:top-6 xl:w-[300px] xl:self-start xl:rounded-panel xl:border xl:border-gray-800/80"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
    >
      <div>
        <h2 className="font-display text-2xl leading-tight text-white">{project.name}</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <span
            className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getStatusColor(project.status)}`}
          >
            {project.status}
          </span>
          <span
            className={`rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getPriorityColor(project.priority)}`}
          >
            {project.priority}
          </span>
          {project.category && (
            <span className="rounded-full border border-gray-800 bg-[#0b0c0d] px-2.5 py-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              {getCategoryLabel(project)}
            </span>
          )}
        </div>
        {project.tags?.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {project.tags.slice(0, 5).map((tag) => (
              <span
                key={tag}
                className="rounded border border-gray-800 px-1.5 py-0.5 font-mono text-[10px] text-gray-500"
              >
                {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="border-t border-gray-800/80 pt-6">
        <div className="flex justify-center">
          <SecurityScoreGlobe score={securityScore} isScanActive={isScanActive} />
        </div>
        <div className="mt-4 text-center">
          <p
            className="eyebrow"
            title="Weighted finding penalty: 25 per critical, 15 per high, 5 per medium, 1 per low, mapped to a bounded 0–100 score."
          >
            Security Score
          </p>
          <p className="mt-1.5 font-mono text-[11px] text-gray-500">
            Last scan:{" "}
            {project.stats?.last_scan_date
              ? new Date(project.stats.last_scan_date).toLocaleDateString()
              : "Never"}
          </p>
        </div>
      </div>

      {project.repository?.url && (
        <div className="border-t border-gray-800/80 pt-5">
          <h4 className="eyebrow mb-2.5">Repository</h4>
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
                {project.repository.branch || "main"}
              </p>
            </div>
          </div>
        </div>
      )}
      {!project.repository?.url &&
        project.scan_config?.scan_mode &&
        project.scan_config.scan_mode !== "repository" &&
        project.scan_config?.dast_target_url && (
          <div className="border-t border-gray-800/80 pt-5">
            <h4 className="eyebrow mb-2.5">Live target</h4>
            <div className="flex items-start gap-2">
              <GlobeAltIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-gray-600" />
              <p className="min-w-0 break-all text-xs text-brass-300">
                {project.scan_config.dast_target_url}
              </p>
            </div>
          </div>
        )}

      {scanners.length > 0 && (
        <div className="border-t border-gray-800/80 pt-5">
          <h4 className="eyebrow mb-2.5">Scanners</h4>
          <div className="flex flex-wrap gap-1.5">
            {scanners.map((scanner) => (
              <span
                key={scanner}
                className="rounded border border-brass-500/20 bg-brass-500/[0.07] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-brass-300"
              >
                {(PROJECT_SCANNER_OPTION_MAP[scanner]?.label || scanner).toUpperCase()}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="border-t border-gray-800/80 pt-5">
        <h4 className="eyebrow mb-2.5">Vulnerabilities</h4>
        <div className="grid grid-cols-2 gap-2">
          {severityCells.map((cell) => (
            <div key={cell.key} className={`rounded-onyx border p-2.5 text-center ${cell.tone}`}>
              <p className="font-display text-2xl leading-none">{cell.value}</p>
              <p className="mt-1 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
                {cell.label}
              </p>
            </div>
          ))}
        </div>
      </div>

      <div className="space-y-2 border-t border-gray-800/80 pt-5">
        <button
          onClick={onEdit}
          className="flex w-full items-center justify-center gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2.5 text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <PencilIcon className="h-4 w-4" />
          <span>Edit Project</span>
        </button>
        <button
          onClick={onDelete}
          className="flex w-full items-center justify-center gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] px-4 py-2.5 text-sm text-red-300 transition-colors hover:border-red-500/40 hover:bg-red-500/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
        >
          <TrashIcon className="h-4 w-4" />
          <span>Delete Project</span>
        </button>
      </div>
    </motion.aside>
  );
};

export default ProjectSidebar;
