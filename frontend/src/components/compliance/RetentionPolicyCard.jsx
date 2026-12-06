import { motion } from "framer-motion";
import { FolderIcon, ArrowPathIcon, PencilIcon, TrashIcon } from "@heroicons/react/24/outline";
import { getActionColor, formatDate } from "./retentionHelpers";

const actionButton =
  "rounded-onyx border px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]";

const RetentionPolicyCard = ({ policy, onExecute, onEdit, onDelete, isExecuting, isDeleting }) => (
  <motion.div
    initial={{ opacity: 0, y: 15 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.3, ease: "easeOut" }}
    className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 transition-colors hover:border-gray-700"
  >
    <div className="mb-4 flex items-start justify-between">
      <div className="flex items-center gap-3">
        <div className="rounded-onyx border border-brass-500/20 bg-brass-500/[0.07] p-2">
          <FolderIcon className="h-6 w-6 text-brass-300" />
        </div>
        <div>
          <h3 className="text-lg font-semibold text-white">
            {policy.policy_type.replace(/_/g, " ").toUpperCase()}
          </h3>
          <p className="text-sm text-gray-500">Retain for {policy.retention_days} days</p>
        </div>
      </div>
      <span
        className={`rounded-onyx border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-eyebrow ${
          policy.enabled
            ? "border-green-500/30 bg-green-500/[0.08] text-green-300"
            : "border-gray-700 bg-gray-800/40 text-gray-400"
        }`}
      >
        {policy.enabled ? "Active" : "Inactive"}
      </span>
    </div>

    <div className="mb-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Action
        </span>
        <span className={`text-sm font-medium ${getActionColor(policy.action)}`}>
          {policy.action.toUpperCase()}
        </span>
      </div>
      {policy.compliance_requirement && (
        <div className="flex items-center justify-between">
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Compliance
          </span>
          <span className="text-sm font-medium text-bronze-300">
            {policy.compliance_requirement}
          </span>
        </div>
      )}
      <div className="flex items-center justify-between">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Created
        </span>
        <span className="text-sm text-gray-300">{formatDate(policy.created_at)}</span>
      </div>
      {policy.last_executed && (
        <div className="flex items-center justify-between">
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Last Executed
          </span>
          <span className="text-sm text-gray-300">{formatDate(policy.last_executed)}</span>
        </div>
      )}
    </div>

    <div className="flex gap-2 border-t border-gray-800/80 pt-4">
      <button
        onClick={() => onExecute(policy.id)}
        disabled={isExecuting}
        className={`${actionButton} flex flex-1 items-center justify-center gap-2 border-green-500/30 bg-green-500/[0.08] text-green-300 hover:bg-green-500/[0.14]`}
      >
        <ArrowPathIcon className="h-4 w-4" />
        Execute
      </button>
      <button
        onClick={() => onEdit(policy)}
        aria-label="Edit policy"
        className={`${actionButton} border-gray-800/80 bg-[#0b0c0d] text-gray-400 hover:border-brass-500/40 hover:text-brass-200`}
      >
        <PencilIcon className="h-4 w-4" />
      </button>
      <button
        onClick={() => onDelete(policy.id)}
        disabled={isDeleting}
        aria-label="Delete policy"
        className={`${actionButton} border-red-500/30 bg-red-500/[0.08] text-red-300 hover:bg-red-500/[0.14]`}
      >
        <TrashIcon className="h-4 w-4" />
      </button>
    </div>
  </motion.div>
);

export default RetentionPolicyCard;
