import { motion } from "framer-motion";
import {
  ExclamationTriangleIcon,
  LockClosedIcon,
  ShieldCheckIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import MetricCard from "../projects/MetricCard";

const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.06 } } };
const item = { hidden: { opacity: 0, y: 15 }, show: { opacity: 1, y: 0 } };

const cardColors = {
  failed: "#d06f66",
  locked: "#d78a4e",
  unverified: "#d3a747",
};

const wellClass = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-5";

const UserSecurityTab = ({ securityOverview, securityLoading }) => {
  if (securityLoading || !securityOverview) return null;

  const metrics = securityOverview.security_metrics || {};

  return (
    <motion.div className="space-y-6" variants={stagger} initial="hidden" animate="show">
      <motion.div className="grid grid-cols-1 gap-6 md:grid-cols-3" variants={stagger}>
        <motion.div variants={item}>
          <MetricCard
            icon={ExclamationTriangleIcon}
            label="Failed Login Attempts"
            value={metrics.users_with_failed_logins || 0}
            color={cardColors.failed}
          />
        </motion.div>
        <motion.div variants={item}>
          <MetricCard
            icon={LockClosedIcon}
            label="Locked Accounts"
            value={metrics.locked_accounts || 0}
            color={cardColors.locked}
          />
        </motion.div>
        <motion.div variants={item}>
          <MetricCard
            icon={ShieldCheckIcon}
            label="Unverified Emails"
            value={metrics.unverified_emails || 0}
            color={cardColors.unverified}
          />
        </motion.div>
      </motion.div>

      <motion.div
        variants={item}
        className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
      >
        <h3 className="mb-4 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Security Overview
        </h3>
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <div className={wellClass}>
            <div className="mb-2 flex items-center gap-3">
              <UserGroupIcon className="h-5 w-5 text-green-300" />
              <h4 className="text-lg font-semibold text-white">Active Sessions</h4>
            </div>
            <p className="font-display text-3xl text-green-300">
              {securityOverview.active_sessions}
            </p>
          </div>
          <div className={wellClass}>
            <div className="mb-2 flex items-center gap-3">
              <UserGroupIcon className="h-5 w-5 text-brass-300" />
              <h4 className="text-lg font-semibold text-white">Recent Registrations</h4>
            </div>
            <p className="font-display text-3xl text-brass-200">
              {securityOverview.recent_registrations}
            </p>
            <p className="mt-1 text-xs text-gray-500">Last 30 days</p>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
};

export default UserSecurityTab;
