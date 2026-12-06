import { motion } from "framer-motion";
import {
  ShieldCheckIcon,
  ExclamationTriangleIcon,
  EyeIcon,
  ArrowDownTrayIcon,
} from "@heroicons/react/24/outline";
import { EmptyState } from "../ui/StyleComponents";
import { formatDate, getFrameworkInfo } from "./complianceHelpers";

const panelClass = "rounded-panel border border-gray-800/80 bg-[#0e1011] overflow-hidden";

const statusTone = (status) => {
  if (status === "completed") return "border-green-500/30 bg-green-500/[0.08] text-green-300";
  if (status === "in_progress") return "border-brass-500/30 bg-brass-500/[0.08] text-brass-200";
  return "border-gray-700 bg-gray-800/40 text-gray-400";
};

const FrameworkResultCard = ({ result }) => {
  const frameworkInfo = getFrameworkInfo(result.framework);
  const isPassing = result.score >= 70;
  const tone = isPassing ? "text-green-300" : "text-orange-300";
  const stroke = isPassing ? "#5daf78" : "#d78a4e";

  return (
    <motion.div
      variants={{
        hidden: { opacity: 0, scale: 0.95 },
        visible: { opacity: 1, scale: 1 },
      }}
    >
      <div className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4">
        <div className="mb-2 flex items-center gap-2">
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            {frameworkInfo?.name}
          </span>
        </div>
        <div className="flex items-end justify-between">
          <div>
            <p className={`font-display text-2xl leading-none ${tone}`}>
              {result.score?.toFixed(0)}%
            </p>
            <p className="mt-1.5 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              {result.passed_controls}/{result.total_controls} controls
            </p>
          </div>
          <div className="h-12 w-12">
            <svg className="transform -rotate-90" viewBox="0 0 36 36">
              <path
                d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                fill="none"
                stroke="rgba(255,255,255,0.08)"
                strokeWidth="3"
              />
              <path
                d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                fill="none"
                stroke={stroke}
                strokeWidth="3"
                strokeDasharray={`${result.score}, 100`}
              />
            </svg>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

const Shell = ({ children }) => (
  <motion.div
    initial={{ opacity: 0 }}
    animate={{ opacity: 1 }}
    transition={{ duration: 0.3 }}
    className={panelClass}
  >
    <div className="border-b border-gray-800/80 p-6">
      <h2 className="text-lg font-semibold text-white">Compliance Assessments</h2>
    </div>
    {children}
  </motion.div>
);

const AssessmentsList = ({
  assessmentsData,
  isLoading,
  isError,
  onRetry,
  onViewAssessment,
  onExportAssessment,
}) => {
  if (isError) {
    return (
      <Shell>
        <div className="p-12 text-center">
          <div className="mb-4 inline-flex rounded-full border border-red-500/20 bg-red-500/[0.06] p-4">
            <ExclamationTriangleIcon className="h-8 w-8 text-red-300" />
          </div>
          <p className="mb-4 text-sm text-gray-400">Failed to load assessments</p>
          <button
            type="button"
            onClick={onRetry}
            className="rounded-onyx border border-brass-500/40 bg-brass-500/[0.08] px-4 py-2 text-sm font-medium text-brass-200 transition-colors hover:bg-brass-500/[0.14] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
          >
            Try Again
          </button>
        </div>
      </Shell>
    );
  }

  if (isLoading) {
    return (
      <Shell>
        <div className="p-12 text-center">
          <div className="mx-auto mb-4 h-12 w-12 animate-spin rounded-full border-2 border-gray-800 border-b-brass-400" />
          <p className="text-sm text-gray-400">Loading assessments...</p>
        </div>
      </Shell>
    );
  }

  if (!assessmentsData?.assessments?.length) {
    return (
      <Shell>
        <EmptyState
          icon={<ShieldCheckIcon className="h-12 w-12" />}
          title="No assessments found"
          description="Create your first compliance assessment"
        />
      </Shell>
    );
  }

  return (
    <Shell>
      <motion.div
        initial="hidden"
        animate="visible"
        variants={{
          visible: { transition: { staggerChildren: 0.06 } },
        }}
        className="divide-y divide-gray-800/80"
      >
        {assessmentsData.assessments.map((assessment) => (
          <motion.div
            key={assessment.id}
            variants={{
              hidden: { opacity: 0, x: -10 },
              visible: { opacity: 1, x: 0 },
            }}
            className="p-6 transition-colors hover:bg-white/[0.015]"
          >
            <div className="mb-4 flex items-start justify-between">
              <div className="flex-1">
                <div className="mb-2 flex items-center gap-3">
                  <h3 className="text-lg font-semibold text-white">
                    Project: {assessment.project_id}
                  </h3>
                  <span
                    className={`rounded-onyx border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-eyebrow ${statusTone(
                      assessment.status
                    )}`}
                  >
                    {assessment.status}
                  </span>
                </div>
                <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Assessed: {formatDate(assessment.assessment_date)}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => onViewAssessment(assessment)}
                  aria-label="View assessment"
                  className="rounded-onyx border border-gray-800/80 bg-[#0b0c0d] p-2 text-gray-400 transition-colors hover:border-brass-500/40 hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                >
                  <EyeIcon className="h-5 w-5" />
                </button>
                <button
                  onClick={() => onExportAssessment(assessment.id)}
                  aria-label="Export assessment"
                  className="rounded-onyx border border-gray-800/80 bg-[#0b0c0d] p-2 text-gray-400 transition-colors hover:border-brass-500/40 hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                >
                  <ArrowDownTrayIcon className="h-5 w-5" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
              {assessment.framework_results?.map((result) => (
                <FrameworkResultCard key={result.framework} result={result} />
              ))}
            </div>
          </motion.div>
        ))}
      </motion.div>
    </Shell>
  );
};

export default AssessmentsList;
