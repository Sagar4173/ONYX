import { motion } from "framer-motion";

const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.06 } } };
const item = { hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } };

const UserSettingsTab = () => (
  <motion.div className="space-y-6" variants={stagger} initial="hidden" animate="show">
    <motion.div
      variants={item}
      className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
    >
      <h3 className="mb-4 text-lg font-semibold text-white">User Management Settings</h3>
      <div className="space-y-4">
        {[
          { title: "Allow User Registration", desc: "Allow users to register new accounts" },
          { title: "Password Policy", desc: "Configure password requirements" },
          { title: "Session Management", desc: "Configure session timeout and security" },
        ].map((setting) => (
          <div
            key={setting.title}
            className="flex items-center justify-between rounded-onyx border border-gray-800/70 border-l-2 border-l-brass-500/40 bg-[#0b0c0d] p-4"
          >
            <div>
              <h4 className="font-medium text-white">{setting.title}</h4>
              <p className="text-sm text-gray-500">{setting.desc}</p>
            </div>
            <button className="rounded-onyx bg-brass-400 px-4 py-2 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/50 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]">
              Configure
            </button>
          </div>
        ))}
      </div>
    </motion.div>
  </motion.div>
);

export default UserSettingsTab;
