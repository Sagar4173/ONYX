import { motion } from "framer-motion";
import { Modal } from "../ui/StyleComponents";
import { formatDate, getFrameworkInfo, getScoreColor } from "./complianceHelpers";

const statWell = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4";

const AssessmentDetailModal = ({ assessment, onClose }) => {
  if (!assessment) return null;

  return (
    <Modal size="xl" isOpen={!!assessment} onClose={onClose} title="Assessment Details">
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.3 }}>
        <motion.div
          initial="hidden"
          animate="visible"
          variants={{
            visible: { transition: { staggerChildren: 0.08 } },
          }}
          className="mb-6 grid grid-cols-2 gap-4"
        >
          {[
            { label: "Project ID", value: assessment.project_id },
            {
              label: "Status",
              value: <span className="capitalize">{assessment.status}</span>,
            },
            {
              label: "Overall Score",
              value: (
                <span
                  className={`font-display text-2xl ${
                    assessment.overall_score >= 70 ? "text-brass-200" : "text-orange-300"
                  }`}
                >
                  {assessment.overall_score?.toFixed(1)}%
                </span>
              ),
            },
            {
              label: "Assessment Date",
              value: formatDate(assessment.assessment_date),
            },
          ].map((stat) => (
            <motion.div
              key={stat.label}
              variants={{
                hidden: { opacity: 0, y: 10 },
                visible: { opacity: 1, y: 0 },
              }}
              className={statWell}
            >
              <p className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                {stat.label}
              </p>
              <p className="text-sm font-medium text-white">{stat.value}</p>
            </motion.div>
          ))}
        </motion.div>

        <div className="space-y-4">
          <h3 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Framework Results
          </h3>
          <motion.div
            initial="hidden"
            animate="visible"
            variants={{
              visible: { transition: { staggerChildren: 0.1 } },
            }}
            className="space-y-4"
          >
            {assessment.framework_results?.map((result) => {
              const frameworkInfo = getFrameworkInfo(result.framework);
              return (
                <motion.div
                  key={result.framework}
                  variants={{
                    hidden: { opacity: 0, y: 15 },
                    visible: { opacity: 1, y: 0 },
                  }}
                >
                  <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
                    <div className="mb-4 flex items-center justify-between">
                      <div>
                        <h4 className="font-semibold text-white">{frameworkInfo?.name}</h4>
                        <p className="text-xs text-gray-500">{frameworkInfo?.fullName}</p>
                      </div>
                      <div
                        className={`rounded-onyx border border-gray-800/70 px-4 py-2 ${getScoreColor(result.score)}`}
                      >
                        <p className="font-display text-2xl leading-none">
                          {result.score?.toFixed(0)}%
                        </p>
                      </div>
                    </div>

                    <div className="mb-4 grid grid-cols-3 gap-4">
                      <div className="text-center">
                        <p className="font-display text-2xl text-green-300">
                          {result.passed_controls}
                        </p>
                        <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Passed
                        </p>
                      </div>
                      <div className="text-center">
                        <p className="font-display text-2xl text-red-300">
                          {result.failed_controls}
                        </p>
                        <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Failed
                        </p>
                      </div>
                      <div className="text-center">
                        <p className="font-display text-2xl text-gray-400">
                          {result.total_controls}
                        </p>
                        <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Total
                        </p>
                      </div>
                    </div>

                    {result.recommendations?.length > 0 && (
                      <div className="rounded-onyx border border-orange-500/25 bg-orange-500/[0.06] p-3">
                        <p className="mb-2 font-mono text-[10px] uppercase tracking-eyebrow text-orange-300">
                          Recommendations
                        </p>
                        <ul className="space-y-1 text-sm text-gray-300">
                          {result.recommendations.slice(0, 3).map((rec, idx) => (
                            <li key={idx}>• {rec}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </motion.div>
              );
            })}
          </motion.div>
        </div>
      </motion.div>
    </Modal>
  );
};

export default AssessmentDetailModal;
