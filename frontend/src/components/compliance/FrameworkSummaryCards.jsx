import { motion } from "framer-motion";
import { frameworks, getScoreBar } from "./complianceHelpers";

const FrameworkSummaryCards = ({ summaryData }) => {
  if (!summaryData) return null;

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.1 } },
      }}
      className="mb-8 grid grid-cols-1 gap-6 md:grid-cols-3"
    >
      {frameworks.slice(0, 3).map((framework, index) => {
        const summary = summaryData.frameworks?.find((f) => f.framework === framework.id);
        const score = summary?.average_score ?? 0;

        return (
          <motion.div
            key={framework.id}
            variants={{
              hidden: { opacity: 0, y: 20 },
              visible: { opacity: 1, y: 0 },
            }}
            className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
          >
            <div className="mb-4 flex items-start justify-between">
              <div>
                <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  {framework.name}
                </p>
                <p className="mt-1 text-sm text-gray-400">
                  {summary?.total_assessments || 0} assessments
                </p>
              </div>
              <span className="font-display text-lg text-gray-600">
                {String(index + 1).padStart(2, "0")}
              </span>
            </div>
            {summary && (
              <div className="space-y-2">
                <div className="flex items-baseline justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                    Avg Score
                  </span>
                  <span
                    className={`font-display text-xl ${score >= 70 ? "text-brass-200" : "text-orange-300"}`}
                  >
                    {score.toFixed(1)}%
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-gray-800/80">
                  <div
                    className={`h-full rounded-full ${getScoreBar(score)} transition-all`}
                    style={{ width: `${score}%` }}
                  />
                </div>
              </div>
            )}
          </motion.div>
        );
      })}
    </motion.div>
  );
};

export default FrameworkSummaryCards;
