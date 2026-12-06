import { motion } from "framer-motion";
import { InformationCircleIcon } from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import SettingCard from "./SettingCard";
import Toggle from "./Toggle";
import SystemInfo from "./SystemInfo";

const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } };
const item = { hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } };

const SystemTab = ({ user }) => (
  <motion.div className="space-y-5" variants={stagger} initial="hidden" animate="show">
    <h2 className="font-display text-lg tracking-wide text-white">System Information</h2>

    <motion.div variants={item}>
      <div className="rounded-onyx border border-brass-500/25 bg-brass-500/[0.06] p-5">
        <div className="flex items-start gap-3">
          <InformationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0 text-brass-400" />
          <div className="min-w-0 flex-1">
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
              Platform Information
            </p>
            <SystemInfo />
          </div>
        </div>
      </div>
    </motion.div>

    <motion.div variants={item}>
      <SettingCard
        title="Maintenance Mode"
        description="Temporarily disable new scans for system maintenance"
        type="danger"
      >
        <Toggle
          label="Maintenance Mode"
          enabled={false}
          onChange={() => toast("Maintenance mode requires admin privileges")}
          disabled={user?.role !== "admin"}
        />
      </SettingCard>
    </motion.div>

    <motion.div variants={item}>
      <SettingCard title="Export Data" description="Download your security scan data and reports">
        <button
          onClick={() =>
            toast.success("Data export initiated! You'll receive an email when ready.")
          }
          className="inline-flex items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2 text-sm font-medium text-gray-200 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          Export Data
        </button>
      </SettingCard>
    </motion.div>
  </motion.div>
);

export default SystemTab;
