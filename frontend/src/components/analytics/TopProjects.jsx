import { motion } from "framer-motion";
import { FolderIcon } from "@heroicons/react/24/outline";
import { EmptyState } from "../../layouts";

const rankTones = [
  "bg-brass-400 text-gray-950",
  "bg-bronze-500 text-gray-950",
  "bg-gray-700 text-gray-200",
];

const TopProjects = ({ projects = [] }) => {
  if (!projects || projects.length === 0) {
    return (
      <EmptyState
        icon={FolderIcon}
        title="No Project Data"
        description="Scan some projects to see analytics"
      />
    );
  }

  return (
    <motion.div
      className="space-y-2.5"
      initial="hidden"
      animate="show"
      variants={{ hidden: {}, show: { transition: { staggerChildren: 0.05 } } }}
    >
      {projects.slice(0, 5).map((project, index) => {
        const totalCritHigh = (project.critical_findings || 0) + (project.high_findings || 0);
        const totalMed = project.medium_findings || 0;
        const totalLow = project.low_findings || 0;
        const total = totalCritHigh + totalMed + totalLow || 1;
        return (
          <motion.div
            key={project.project_name}
            variants={{
              hidden: { opacity: 0, x: -15 },
              show: { opacity: 1, x: 0 },
            }}
            className="flex items-center justify-between gap-4 rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4 transition-colors hover:border-gray-700"
          >
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <div
                className={`flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-onyx font-mono text-xs font-semibold ${
                  rankTones[index] || "bg-gray-800 text-gray-400"
                }`}
              >
                {index + 1}
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-white">{project.project_name}</p>
                <p className="font-mono text-[10px] uppercase tracking-wider text-gray-600">
                  {project.scans_count} scans
                </p>
              </div>
            </div>
            <div className="ml-2 flex-shrink-0 text-right">
              <div className="flex items-center justify-end gap-2">
                {project.critical_findings > 0 && (
                  <span className="rounded-full border border-red-500/25 bg-red-500/[0.07] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-red-300">
                    {project.critical_findings} critical
                  </span>
                )}
                {project.high_findings > 0 && (
                  <span className="rounded-full border border-orange-500/25 bg-orange-500/[0.07] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-orange-300">
                    {project.high_findings} high
                  </span>
                )}
              </div>
              <div className="ml-auto mt-1.5 flex h-1.5 max-w-[120px] overflow-hidden rounded-full bg-gray-800">
                <motion.div
                  className="h-full bg-red-500"
                  initial={{ width: 0 }}
                  animate={{ width: `${(totalCritHigh / total) * 100}%` }}
                  transition={{ duration: 0.6, delay: 0.2 }}
                />
                <motion.div
                  className="h-full bg-brass-500"
                  initial={{ width: 0 }}
                  animate={{ width: `${(totalMed / total) * 100}%` }}
                  transition={{ duration: 0.6, delay: 0.3 }}
                />
                <motion.div
                  className="h-full bg-blue-500"
                  initial={{ width: 0 }}
                  animate={{ width: `${(totalLow / total) * 100}%` }}
                  transition={{ duration: 0.6, delay: 0.4 }}
                />
              </div>
              <p className="mt-1 font-mono text-[10px] text-gray-600">
                {project.total_findings} total findings
              </p>
            </div>
          </motion.div>
        );
      })}
    </motion.div>
  );
};

export default TopProjects;
