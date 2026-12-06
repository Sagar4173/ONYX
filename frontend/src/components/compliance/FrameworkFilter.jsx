import { motion } from "framer-motion";
import { frameworks } from "./complianceHelpers";

const containerVariants = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.04 } },
};

const itemVariants = {
  hidden: { opacity: 0, y: -5 },
  visible: { opacity: 1, y: 0 },
};

const activeClass = "border-brass-500/40 bg-brass-500/[0.08] text-brass-200";
const idleClass =
  "border-gray-800 bg-[#0b0c0d] text-gray-400 hover:border-gray-700 hover:text-gray-200";

const FrameworkFilter = ({ selectedFramework, setSelectedFramework }) => (
  <motion.div
    initial={{ opacity: 0, y: -10 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.3, ease: "easeOut" }}
    className="mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-3 lg:p-4"
  >
    <motion.div
      variants={containerVariants}
      initial="hidden"
      animate="visible"
      className="flex flex-wrap gap-2"
    >
      <motion.div variants={itemVariants}>
        <button
          onClick={() => setSelectedFramework("all")}
          className={`rounded-onyx border px-3 py-1.5 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] lg:px-4 lg:py-2 lg:text-sm ${
            selectedFramework === "all" ? activeClass : idleClass
          }`}
        >
          All Frameworks
        </button>
      </motion.div>
      {frameworks.map((framework) => (
        <motion.div key={framework.id} variants={itemVariants}>
          <button
            onClick={() => setSelectedFramework(framework.id)}
            className={`rounded-onyx border px-3 py-1.5 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] lg:px-4 lg:py-2 lg:text-sm ${
              selectedFramework === framework.id ? activeClass : idleClass
            }`}
          >
            {framework.name}
          </button>
        </motion.div>
      ))}
    </motion.div>
  </motion.div>
);

export default FrameworkFilter;
