import { useState } from "react";
import { motion } from "framer-motion";
import {
  FolderIcon,
  DocumentChartBarIcon,
  KeyIcon,
  LockClosedIcon,
  LockOpenIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";

const roleBadgeColors = {
  admin: "border-red-500/30 bg-red-500/10 text-red-300",
  security_manager: "border-bronze-500/30 bg-bronze-500/10 text-bronze-200",
  developer: "border-brass-500/30 bg-brass-500/10 text-brass-300",
  viewer: "border-gray-700/60 bg-gray-800/30 text-gray-400",
};

const statusBadgeColors = {
  active: "border-green-500/30 bg-green-500/10 text-green-300",
  inactive: "border-gray-700/60 bg-gray-800/30 text-gray-400",
  suspended: "border-red-500/30 bg-red-500/10 text-red-300",
  pending_verification: "border-brass-500/30 bg-brass-500/10 text-brass-300",
};

const actionButton =
  "rounded-onyx p-1.5 text-gray-500 transition-colors hover:bg-[#0b0c0d] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40";

const UserRow = ({ user, onEditRole, onEditStatus, onDelete }) => {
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
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-brass-500/20 bg-brass-500/[0.07] font-display text-lg text-brass-300">
            {user.username?.charAt(0).toUpperCase() || "U"}
          </div>
          <div>
            <p className="text-sm font-medium text-white">{user.username}</p>
            <p className="text-xs text-gray-500">{user.email}</p>
          </div>
        </div>
      </td>
      <td className="px-4 py-3">
        <span
          className={`inline-block rounded-onyx border px-2 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${roleBadgeColors[user.role] || roleBadgeColors.viewer}`}
        >
          {user.role?.replace("_", " ")}
        </span>
      </td>
      <td className="px-4 py-3">
        <span
          className={`inline-block rounded-onyx border px-2 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${statusBadgeColors[user.status] || statusBadgeColors.inactive}`}
        >
          {user.status?.replace("_", " ")}
        </span>
      </td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-4 font-mono text-xs text-gray-400">
          <span className="flex items-center gap-1">
            <FolderIcon className="h-4 w-4 text-gray-500" />
            {user.project_count || 0}
          </span>
          <span className="flex items-center gap-1">
            <DocumentChartBarIcon className="h-4 w-4 text-gray-500" />
            {user.scan_count || 0}
          </span>
        </div>
      </td>
      <td className="px-4 py-3 font-mono text-xs text-gray-500">
        {user.last_login ? new Date(user.last_login).toLocaleDateString() : "Never"}
      </td>
      <td className="px-4 py-3">
        <div
          className={`flex items-center gap-2 transition-opacity focus-within:opacity-100 ${
            showActions ? "opacity-100" : "opacity-100 sm:opacity-0"
          }`}
        >
          <button
            onClick={() => onEditRole(user)}
            className={`${actionButton} hover:text-brass-300`}
            title="Change Role"
          >
            <KeyIcon className="h-4 w-4" />
          </button>
          <button
            onClick={() => onEditStatus(user)}
            className={`${actionButton} hover:text-orange-300`}
            title="Change Status"
          >
            {user.status === "active" ? (
              <LockOpenIcon className="h-4 w-4" />
            ) : (
              <LockClosedIcon className="h-4 w-4" />
            )}
          </button>
          <button
            onClick={() => onDelete(user)}
            className={`${actionButton} hover:text-red-300`}
            title="Delete User"
          >
            <TrashIcon className="h-4 w-4" />
          </button>
        </div>
      </td>
    </motion.tr>
  );
};

export default UserRow;
