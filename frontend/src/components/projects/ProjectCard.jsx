import { useState } from "react";
import { EllipsisVerticalIcon, PencilIcon, TrashIcon } from "@heroicons/react/24/outline";
import { Badge } from "../ui/StyleComponents";
import { motion } from "framer-motion";

const priorityConfig = {
  critical: { badge: "danger" },
  high: { badge: "warning" },
  medium: { badge: "warning" },
  low: { badge: "info" },
};

const statusConfig = {
  active: { border: "border-l-green-500/70", dot: "success" },
  inactive: { border: "border-l-amber-500/70", dot: "warning" },
  archived: { border: "border-l-gray-600", dot: "neutral" },
};

const getScoreTone = (score) => {
  if (score >= 80) return { stroke: "#5daf78", text: "text-green-400" };
  if (score >= 50) return { stroke: "#d3a747", text: "text-brass-300" };
  return { stroke: "#d06f66", text: "text-red-300" };
};

const severityDots = [
  { key: "critical", color: "#d06f66", label: "Critical" },
  { key: "high", color: "#d78a4e", label: "High" },
  { key: "medium", color: "#d3a747", label: "Medium" },
  { key: "low", color: "#719fb4", label: "Low" },
];

const ProjectCard = ({ project, selected, onSelect, onView, onEdit, onDelete }) => {
  const [showActions, setShowActions] = useState(false);
  const status = statusConfig[project.status] || statusConfig.active;
  const priority = priorityConfig[project.priority] || priorityConfig.low;
  const score = project.security_score ?? 0;
  const scoreTone = getScoreTone(score);
  const issues = project.vulnerability_count || {};
  const displayTags = (project.tags || []).slice(0, 3);
  const extraTags = (project.tags || []).length - 3;

  const repositoryOrTarget = project.repository_url || project.dast_target_url || "";
  const repoDisplay = repositoryOrTarget.replace(/^https?:\/\//, "").replace(/\/$/, "");

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.98 }}
      transition={{ duration: 0.2 }}
      className={`group relative cursor-pointer rounded-panel border border-l-2 border-gray-800/80 bg-[#0e1011] transition-colors hover:border-gray-700 ${status.border} ${
        selected ? "border-brass-500/50 ring-1 ring-brass-500/20" : ""
      }`}
      onClick={() => onView?.(project)}
    >
      <div className="p-4">
        <div className="flex items-start gap-3">
          {onSelect && (
            <div className="pt-1" onClick={(e) => e.stopPropagation()}>
              <input
                type="checkbox"
                checked={selected}
                onChange={() => onSelect(project.id)}
                aria-label={`Select ${project.name}`}
                className="h-4 w-4 cursor-pointer rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
              />
            </div>
          )}

          <div className="min-w-0 flex-1">
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <h3 className="truncate text-sm font-medium text-white">{project.name}</h3>
              <Badge variant={priority.badge} size="xs">
                {project.priority}
              </Badge>
              <Badge
                variant={
                  status.dot === "success"
                    ? "success"
                    : status.dot === "warning"
                      ? "warning"
                      : "default"
                }
                size="xs"
              >
                {project.status}
              </Badge>
            </div>
            {project.description && (
              <p className="mb-2 line-clamp-2 text-sm text-gray-500">{project.description}</p>
            )}
            {repoDisplay && (
              <p className="mb-2 truncate font-mono text-[10px] text-gray-600">{repoDisplay}</p>
            )}
          </div>

          <div
            className="relative opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => setShowActions(!showActions)}
              aria-label="Project actions"
              className="rounded-onyx p-1.5 text-gray-600 transition-colors hover:bg-white/[0.04] hover:text-white"
            >
              <EllipsisVerticalIcon className="h-5 w-5" />
            </button>
            {showActions && (
              <>
                <div className="fixed inset-0 z-10" onClick={() => setShowActions(false)} />
                <div className="absolute right-0 top-full z-20 mt-1 w-40 rounded-onyx border border-gray-800 bg-[#111314] py-1 shadow-panel">
                  <button
                    onClick={() => {
                      setShowActions(false);
                      onEdit?.(project);
                    }}
                    className="flex w-full items-center gap-2 px-4 py-2 text-sm text-gray-300 transition-colors hover:bg-white/[0.04] hover:text-white"
                  >
                    <PencilIcon className="h-4 w-4" /> Edit
                  </button>
                  <button
                    onClick={() => {
                      setShowActions(false);
                      onDelete?.(project);
                    }}
                    className="flex w-full items-center gap-2 px-4 py-2 text-sm text-red-300 transition-colors hover:bg-red-500/10 hover:text-red-200"
                  >
                    <TrashIcon className="h-4 w-4" /> Delete
                  </button>
                </div>
              </>
            )}
          </div>
        </div>

        <div className="mt-3 flex items-end justify-between border-t border-gray-800/70 pt-3">
          <div className="flex items-center gap-3">
            <div className="relative h-11 w-11 flex-shrink-0">
              <svg className="h-11 w-11 -rotate-90" viewBox="0 0 36 36" aria-hidden="true">
                <circle
                  cx="18"
                  cy="18"
                  r="15.5"
                  fill="none"
                  stroke="rgba(244, 241, 234, 0.08)"
                  strokeWidth="2.5"
                />
                <circle
                  cx="18"
                  cy="18"
                  r="15.5"
                  fill="none"
                  stroke={scoreTone.stroke}
                  strokeWidth="2.5"
                  strokeDasharray={`${(score / 100) * 97.4} 97.4`}
                  strokeLinecap="round"
                />
              </svg>
              <span
                className={`absolute inset-0 flex items-center justify-center font-mono text-[11px] ${scoreTone.text}`}
              >
                {score}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {severityDots.map(({ key, color, label }) => (
                <div
                  key={key}
                  className="flex items-center gap-1"
                  title={`${label}: ${issues[key] || 0}`}
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: color, opacity: (issues[key] || 0) > 0 ? 1 : 0.18 }}
                  />
                  <span className="font-mono text-[10px] text-gray-600">{issues[key] || 0}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="text-right">
            {displayTags.length > 0 && (
              <div className="mb-1 flex flex-wrap items-center justify-end gap-1">
                {displayTags.map((tag) => (
                  <span
                    key={tag}
                    className="rounded border border-gray-800 px-1.5 py-0.5 font-mono text-[9px] text-gray-500"
                  >
                    {tag}
                  </span>
                ))}
                {extraTags > 0 && (
                  <span className="font-mono text-[9px] text-gray-600">+{extraTags}</span>
                )}
              </div>
            )}
            {project.last_scan && (
              <p className="font-mono text-[9px] uppercase tracking-wider text-gray-600">
                Scanned {new Date(project.last_scan).toLocaleDateString()}
              </p>
            )}
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default ProjectCard;
