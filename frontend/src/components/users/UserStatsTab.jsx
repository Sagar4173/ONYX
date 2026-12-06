import { motion } from "framer-motion";
import {
  UsersIcon,
  CheckCircleIcon,
  ClockIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import MetricCard from "../projects/MetricCard";

const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.06 } } };
const item = { hidden: { opacity: 0, y: 15 }, show: { opacity: 1, y: 0 } };

const cardColors = {
  total: "#d3a747",
  active: "#5daf78",
  pending: "#d78a4e",
  suspended: "#d06f66",
};

const roleBarColors = {
  admin: "bg-red-400",
  security_manager: "bg-orange-400",
  developer: "bg-brass-400",
  viewer: "bg-gray-500",
};

const UserStatsTab = ({ statistics, statsLoading }) => {
  if (statsLoading || !statistics) return null;

  const roleDist = statistics?.role_distribution || {};
  const roleTotal = Object.values(roleDist).reduce((a, b) => a + b, 0) || 1;

  return (
    <motion.div className="space-y-6" variants={stagger} initial="hidden" animate="show">
      <motion.div
        className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4"
        variants={stagger}
      >
        <motion.div variants={item}>
          <MetricCard
            icon={UsersIcon}
            label="Total Users"
            value={statistics.total_users}
            color={cardColors.total}
          />
        </motion.div>
        <motion.div variants={item}>
          <MetricCard
            icon={CheckCircleIcon}
            label="Active Users"
            value={statistics.active_users}
            color={cardColors.active}
          />
        </motion.div>
        <motion.div variants={item}>
          <MetricCard
            icon={ClockIcon}
            label="Pending Users"
            value={statistics.pending_users}
            color={cardColors.pending}
          />
        </motion.div>
        <motion.div variants={item}>
          <MetricCard
            icon={ExclamationTriangleIcon}
            label="Suspended Users"
            value={statistics.suspended_users}
            color={cardColors.suspended}
          />
        </motion.div>
      </motion.div>

      {Object.keys(roleDist).length > 0 && (
        <motion.div
          variants={item}
          className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
        >
          <h3 className="mb-4 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Role Distribution
          </h3>
          <div className="space-y-3">
            {Object.entries(roleDist).map(([role, count]) => {
              const pct = Math.round((count / roleTotal) * 100);
              return (
                <div key={role}>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-sm capitalize text-gray-300">
                      {role.replace("_", " ")}
                    </span>
                    <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                      {count} ({pct}%)
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-gray-800/80">
                    <motion.div
                      className={`h-full rounded-full ${roleBarColors[role] || roleBarColors.viewer}`}
                      initial={{ width: 0 }}
                      animate={{ width: `${pct}%` }}
                      transition={{ duration: 0.8, ease: "easeOut" }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </motion.div>
      )}
    </motion.div>
  );
};

export default UserStatsTab;
