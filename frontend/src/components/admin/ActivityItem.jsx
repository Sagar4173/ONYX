import { motion } from "framer-motion";
import {
  UserPlusIcon,
  KeyIcon,
  FolderIcon,
  CheckCircleIcon,
  XCircleIcon,
  ExclamationTriangleIcon,
  ClockIcon,
  BoltIcon,
} from "@heroicons/react/24/outline";

const iconMap = {
  user: UserPlusIcon,
  login: KeyIcon,
  folder: FolderIcon,
  check: CheckCircleIcon,
  warning: ExclamationTriangleIcon,
  x: XCircleIcon,
  clock: ClockIcon,
};

const ActivityItem = ({ activity }) => {
  const Icon = iconMap[activity.icon] || BoltIcon;

  const getColor = () => {
    if (activity.type?.includes("completed"))
      return "border-green-500/25 bg-green-500/10 text-green-300";
    if (activity.type?.includes("partial"))
      return "border-amber-500/25 bg-amber-500/10 text-amber-300";
    if (activity.type?.includes("failed")) return "border-red-500/25 bg-red-500/10 text-red-300";
    if (activity.type?.includes("user"))
      return "border-brass-500/25 bg-brass-500/10 text-brass-300";
    if (activity.type?.includes("project"))
      return "border-bronze-500/25 bg-bronze-500/10 text-bronze-200";
    return "border-gray-800 bg-gray-800/30 text-gray-400";
  };

  const formatTime = (timestamp) => {
    const date = new Date(timestamp);
    const now = new Date();
    const diff = now - date;
    if (diff < 60000) return "Just now";
    if (diff < 3600000) return `${Math.floor(diff / 60000)}m ago`;
    if (diff < 86400000) return `${Math.floor(diff / 3600000)}h ago`;
    return date.toLocaleDateString();
  };

  return (
    <motion.div
      initial={{ opacity: 0, x: -10 }}
      animate={{ opacity: 1, x: 0 }}
      className="flex items-start gap-3 rounded-onyx p-3 transition-colors hover:bg-white/[0.015]"
    >
      <div className={`rounded-onyx border p-2 ${getColor()}`}>
        <Icon className="h-4 w-4" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="truncate text-sm text-white">{activity.title}</p>
        <p className="text-xs text-gray-500">{activity.description}</p>
      </div>
      <span className="whitespace-nowrap font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
        {formatTime(activity.timestamp)}
      </span>
    </motion.div>
  );
};

export default ActivityItem;
