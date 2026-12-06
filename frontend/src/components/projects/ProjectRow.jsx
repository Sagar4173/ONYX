import { useState } from "react";
import { EllipsisVerticalIcon, PencilIcon, TrashIcon } from "@heroicons/react/24/outline";
import { Badge, StatusDot } from "../ui/StyleComponents";

const priorityBadgeMap = { critical: "danger", high: "warning", medium: "warning", low: "info" };
const statusDotMap = { active: "success", inactive: "warning", archived: "neutral" };

const getScoreTone = (score) => {
  if (score >= 80) return "text-green-400";
  if (score >= 50) return "text-brass-300";
  return "text-red-300";
};

const severityDotMap = [
  { key: "critical", color: "#d06f66" },
  { key: "high", color: "#d78a4e" },
  { key: "medium", color: "#d3a747" },
  { key: "low", color: "#719fb4" },
];

const ProjectRow = ({ project, selected, onSelect, onView, onEdit, onDelete }) => {
  const [showActions, setShowActions] = useState(false);
  const issues = project.vulnerability_count || {};

  return (
    <div
      className={`flex cursor-pointer items-center gap-4 rounded-onyx border px-4 py-3 transition-colors ${
        selected
          ? "border-gray-700 bg-[#0e1011]"
          : "border-transparent hover:border-gray-800 hover:bg-[#0e1011]"
      }`}
      onClick={() => onView?.(project)}
    >
      {onSelect && (
        <div onClick={(e) => e.stopPropagation()}>
          <input
            type="checkbox"
            checked={selected}
            onChange={() => onSelect(project.id)}
            aria-label={`Select ${project.name}`}
            className="h-4 w-4 cursor-pointer rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
          />
        </div>
      )}

      <StatusDot status={statusDotMap[project.status] || "neutral"} />

      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium text-white">{project.name}</span>
          <Badge variant={priorityBadgeMap[project.priority] || "default"} size="xs">
            {project.priority}
          </Badge>
        </div>
        {project.description && (
          <p className="truncate text-xs text-gray-600">{project.description}</p>
        )}
      </div>

      <span
        className={`w-10 text-right font-mono text-sm font-medium ${getScoreTone(project.security_score)}`}
      >
        {project.security_score ?? "—"}
      </span>

      <div className="flex items-center gap-1.5">
        {severityDotMap.map(({ key, color }) => (
          <span
            key={key}
            className="h-1.5 w-1.5 rounded-full"
            style={{ backgroundColor: color, opacity: (issues[key] || 0) > 0 ? 1 : 0.18 }}
            title={`${key}: ${issues[key] || 0}`}
          />
        ))}
      </div>

      <span className="w-24 text-right font-mono text-[10px] uppercase tracking-wider text-gray-600">
        {project.last_scan ? new Date(project.last_scan).toLocaleDateString() : "—"}
      </span>

      <div className="relative" onClick={(e) => e.stopPropagation()}>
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
  );
};

export default ProjectRow;
