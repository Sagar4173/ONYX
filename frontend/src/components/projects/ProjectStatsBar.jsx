import { motion } from "framer-motion";
import {
  FolderIcon,
  PlayIcon,
  ShieldCheckIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import MetricCard from "./MetricCard";

const ProjectStatsBar = ({ analytics, isLoading }) => {
  if (isLoading) {
    return (
      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="h-28 animate-pulse rounded-panel border border-gray-800/80 bg-[#0e1011]"
          />
        ))}
      </div>
    );
  }

  if (!analytics) return null;

  const metrics = [
    {
      label: "Total Projects",
      value: analytics.total_projects ?? analytics.totalProjects ?? 0,
      icon: FolderIcon,
      color: "#d3a747",
    },
    {
      label: "Active Scans",
      value: analytics.active_scans ?? analytics.activeScans ?? 0,
      icon: PlayIcon,
      color: "#ac8562",
    },
    {
      label: "Avg Security Score",
      value: `${analytics.average_score ?? analytics.averageScore ?? 0}%`,
      icon: ShieldCheckIcon,
      color: "#5daf78",
    },
    {
      label: "Open Issues",
      value: analytics.total_issues ?? analytics.totalIssues ?? 0,
      icon: ExclamationTriangleIcon,
      color: "#d06f66",
    },
  ];

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.06 } },
      }}
      className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
    >
      {metrics.map((metric) => (
        <motion.div
          key={metric.label}
          variants={{
            hidden: { opacity: 0, y: 10 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <MetricCard {...metric} />
        </motion.div>
      ))}
    </motion.div>
  );
};

export default ProjectStatsBar;
