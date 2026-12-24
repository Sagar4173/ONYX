import { motion } from "framer-motion";
import {
  ChartBarIcon,
  ExclamationTriangleIcon,
  ShieldCheckIcon,
  ClockIcon,
} from "@heroicons/react/24/outline";
import MetricCard from "./MetricCard";

const MetricsDashboard = ({
  stats = {},
  totalVulns,
  securityScore,
  scanCompleted,
  lastScanDate,
}) => {
  const hasScore = securityScore !== null && securityScore !== undefined;
  const metrics = [
    {
      icon: ChartBarIcon,
      label: "Total Scans",
      color: "#d3a747",
      value: stats.total_scans || 0,
    },
    {
      icon: ExclamationTriangleIcon,
      label: "Vulnerabilities",
      color: "#d06f66",
      value: totalVulns,
    },
    {
      icon: ShieldCheckIcon,
      label: "Security Score",
      color: hasScore ? "#5daf78" : "#74716a",
      value: hasScore ? Math.round(securityScore) : "—",
    },
    {
      icon: ClockIcon,
      label: "Last Scan",
      color: "#ac8562",
      value: scanCompleted ? "Just now" : lastScanDate ? "View History" : "Never",
      formatter: (v) => v,
    },
  ];

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.08 } },
      }}
      className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6"
    >
      {metrics.map((m, i) => (
        <motion.div
          key={i}
          variants={{
            hidden: { opacity: 0, y: 15 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <MetricCard {...m} />
        </motion.div>
      ))}
    </motion.div>
  );
};

export default MetricsDashboard;
