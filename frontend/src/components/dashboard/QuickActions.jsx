import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import {
  PlusIcon,
  PlayIcon,
  DocumentChartBarIcon,
  ChartBarIcon,
} from "@heroicons/react/24/outline";

const actions = [
  {
    name: "New Project",
    description: "Connect a repository",
    icon: PlusIcon,
    to: "/projects?action=new",
    shortcut: "N",
  },
  {
    name: "Run Scan",
    description: "Start a security scan",
    icon: PlayIcon,
    to: "/projects",
    shortcut: "S",
  },
  {
    name: "View Reports",
    description: "Review every finding",
    icon: DocumentChartBarIcon,
    to: "/reports",
    shortcut: "R",
  },
  {
    name: "Analytics",
    description: "Read the trend",
    icon: ChartBarIcon,
    to: "/analytics",
    shortcut: "A",
  },
];

const container = {
  hidden: {},
  show: { transition: { staggerChildren: 0.05 } },
};
const itemAnim = { hidden: { opacity: 0, y: 8 }, show: { opacity: 1, y: 0 } };

const QuickActions = () => (
  <motion.div className="space-y-px" variants={container} initial="hidden" animate="show">
    {actions.map((action) => (
      <motion.div key={action.name} variants={itemAnim}>
        <Link
          to={action.to}
          className="group flex items-center gap-3 border-b border-gray-800/60 px-1 py-3 transition-colors last:border-b-0 hover:bg-white/[0.02] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          <span className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-onyx border border-gray-800 text-gray-500 transition-colors group-hover:border-brass-500/40 group-hover:text-brass-300">
            <action.icon className="h-4 w-4" aria-hidden="true" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[13px] font-medium text-gray-200 group-hover:text-white">
              {action.name}
            </span>
            <span className="block text-[11px] text-gray-500">{action.description}</span>
          </span>
          <kbd className="rounded border border-gray-800 px-1.5 py-0.5 font-mono text-[10px] text-gray-600 group-hover:border-gray-700 group-hover:text-gray-500">
            {action.shortcut}
          </kbd>
        </Link>
      </motion.div>
    ))}
  </motion.div>
);

export default QuickActions;
