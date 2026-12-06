import { motion } from "framer-motion";
import { CpuChipIcon, ClockIcon } from "@heroicons/react/24/outline";
import { EmptyState } from "../../layouts";

const formatDuration = (seconds) => {
  if (!seconds || seconds === 0) return "N/A";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  return `${Math.round(seconds / 60)}m ${Math.round(seconds % 60)}s`;
};

const successTone = (rate) => {
  if (rate >= 90) return "border-green-500/25 bg-green-500/[0.07] text-green-300";
  if (rate >= 70) return "border-brass-500/25 bg-brass-500/[0.07] text-brass-200";
  return "border-red-500/25 bg-red-500/[0.07] text-red-300";
};

const ScannerPerformance = ({ scanners = {} }) => {
  const scannerList = Object.entries(scanners).map(([name, stats]) => ({
    name,
    ...stats,
  }));

  if (scannerList.length === 0) {
    return (
      <EmptyState
        icon={CpuChipIcon}
        title="No Scanner Data"
        description="Run scans to see scanner performance"
      />
    );
  }

  return (
    <motion.div
      className="space-y-2.5"
      initial="hidden"
      animate="show"
      variants={{ hidden: {}, show: { transition: { staggerChildren: 0.06 } } }}
    >
      {scannerList.slice(0, 6).map((scanner) => {
        const successRate =
          scanner.total_runs > 0
            ? Math.round((scanner.successful_runs / scanner.total_runs) * 100)
            : 0;
        return (
          <motion.div
            key={scanner.name}
            variants={{
              hidden: { opacity: 0, y: 10 },
              show: { opacity: 1, y: 0 },
            }}
            className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4"
          >
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-sm font-medium capitalize text-white">
                <CpuChipIcon className="h-4 w-4 flex-shrink-0 text-brass-300" /> {scanner.name}
              </span>
              <span
                className={`rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${successTone(
                  successRate
                )}`}
              >
                {successRate}% success
              </span>
            </div>
            <div className="mb-2 h-1.5 overflow-hidden rounded-full bg-gray-800">
              <motion.div
                className="h-full rounded-full bg-green-400"
                initial={{ width: 0 }}
                animate={{ width: `${successRate}%` }}
                transition={{ duration: 0.6, ease: "easeOut" }}
              />
            </div>
            <div className="grid grid-cols-3 gap-2 text-xs text-gray-400">
              <div className="min-w-0">
                <span className="text-gray-600">Runs:</span> {scanner.total_runs}
              </div>
              <div className="min-w-0">
                <span className="text-gray-600">Findings:</span> {scanner.total_findings}
              </div>
              <div className="flex min-w-0 items-center gap-1">
                <ClockIcon className="h-3 w-3 flex-shrink-0 text-gray-600" />{" "}
                {formatDuration(scanner.avg_duration)}
              </div>
            </div>
          </motion.div>
        );
      })}
    </motion.div>
  );
};

export default ScannerPerformance;
