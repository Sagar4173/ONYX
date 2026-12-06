import { useState } from "react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { UsersIcon, EyeIcon, TrashIcon } from "@heroicons/react/24/outline";

const actionButton =
  "rounded-onyx p-1.5 text-gray-500 transition-colors hover:bg-[#0b0c0d] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40";

const ProjectRow = ({ project, onDelete }) => {
  const [showActions, setShowActions] = useState(false);

  return (
    <motion.tr
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      whileHover={{ backgroundColor: "rgba(244,241,234,0.02)" }}
      className="border-b border-gray-800/60 transition-colors"
      onMouseEnter={() => setShowActions(true)}
      onMouseLeave={() => setShowActions(false)}
    >
      <td className="px-4 py-3">
        <div>
          <Link
            to={`/project/${project.id}`}
            className="text-sm font-medium text-white transition-colors hover:text-brass-300"
          >
            {project.name}
          </Link>
          <p className="max-w-xs truncate text-xs text-gray-500">{project.description}</p>
        </div>
      </td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          <UsersIcon className="h-4 w-4 text-gray-500" />
          <span className="text-sm text-gray-400">{project.owner?.username || "Unknown"}</span>
        </div>
      </td>
      <td className="px-4 py-3 font-mono text-xs text-gray-400">
        {project.total_scans || 0} scans
      </td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          {project.critical_findings > 0 && (
            <span className="rounded-onyx border border-red-500/30 bg-red-500/10 px-2 py-0.5 font-mono text-[10px] uppercase tracking-eyebrow text-red-300">
              {project.critical_findings} critical
            </span>
          )}
          <span className="font-mono text-xs text-gray-400">
            {project.total_findings || 0} total
          </span>
        </div>
      </td>
      <td className="px-4 py-3 font-mono text-xs text-gray-500">
        {project.created_at ? new Date(project.created_at).toLocaleDateString() : "Unknown"}
      </td>
      <td className="px-4 py-3">
        <div
          className={`flex items-center gap-2 transition-opacity focus-within:opacity-100 ${
            showActions ? "opacity-100" : "opacity-100 sm:opacity-0"
          }`}
        >
          <Link
            to={`/project/${project.id}`}
            className={`${actionButton} hover:text-brass-300`}
            title="View Project"
          >
            <EyeIcon className="h-4 w-4" />
          </Link>
          <button
            onClick={() => onDelete(project)}
            className={`${actionButton} hover:text-red-300`}
            title="Delete Project"
          >
            <TrashIcon className="h-4 w-4" />
          </button>
        </div>
      </td>
    </motion.tr>
  );
};

export default ProjectRow;
