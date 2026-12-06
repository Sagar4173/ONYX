import { motion } from "framer-motion";
import { Button, Modal } from "../ui/StyleComponents";
import { policyTypes, retentionActions } from "./retentionHelpers";

const inputClass =
  "w-full rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-4 py-3 text-sm text-white transition-colors placeholder:text-gray-600 focus:border-brass-500/50 focus:outline-none focus:ring-1 focus:ring-brass-500/40";

const RetentionFormModal = ({
  isOpen,
  onClose,
  formData,
  setFormData,
  editingPolicy,
  onSubmit,
  isPending,
}) => (
  <Modal
    isOpen={isOpen}
    onClose={onClose}
    title={`${editingPolicy ? "Edit" : "Create"} Retention Policy`}
    size="lg"
    footer={
      <>
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" form="retention-form" variant="primary" isLoading={isPending}>
          {editingPolicy ? "Update" : "Create"} Policy
        </Button>
      </>
    }
  >
    <form id="retention-form" onSubmit={onSubmit} className="space-y-6">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2 }}
      >
        <label className="mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Policy Type *
        </label>
        <select
          value={formData.policy_type}
          onChange={(e) => setFormData({ ...formData, policy_type: e.target.value })}
          className={inputClass}
          required
        >
          {policyTypes.map((type) => (
            <option key={type.value} value={type.value}>
              {type.label}
            </option>
          ))}
        </select>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.05 }}
      >
        <label className="mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Retention Period (Days) *
        </label>
        <input
          type="number"
          value={formData.retention_days}
          onChange={(e) => setFormData({ ...formData, retention_days: parseInt(e.target.value) })}
          min="1"
          max="3650"
          className={inputClass}
          required
        />
        <p className="mt-2 text-xs text-gray-500">
          Common periods: 30 days, 90 days, 1 year (365), 7 years (2555)
        </p>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.1 }}
      >
        <label className="mb-3 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Retention Action *
        </label>
        <motion.div
          initial="hidden"
          animate="visible"
          variants={{
            visible: { transition: { staggerChildren: 0.05 } },
          }}
          className="grid grid-cols-2 gap-3"
        >
          {retentionActions.map((action) => {
            const selected = formData.action === action.value;
            return (
              <motion.div
                key={action.value}
                variants={{
                  hidden: { opacity: 0, scale: 0.95 },
                  visible: { opacity: 1, scale: 1 },
                }}
              >
                <button
                  type="button"
                  onClick={() => setFormData({ ...formData, action: action.value })}
                  className={`w-full rounded-onyx border p-4 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] ${
                    selected
                      ? "border-brass-500/50 bg-brass-500/[0.08]"
                      : "border-gray-800/80 bg-[#0b0c0d] hover:border-gray-700"
                  }`}
                >
                  <p className={`text-sm font-medium ${action.color}`}>{action.label}</p>
                  <p className="mt-1 text-xs text-gray-500">{action.description}</p>
                </button>
              </motion.div>
            );
          })}
        </motion.div>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.15 }}
      >
        <label className="mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Compliance Requirement (Optional)
        </label>
        <input
          type="text"
          value={formData.compliance_requirement}
          onChange={(e) => setFormData({ ...formData, compliance_requirement: e.target.value })}
          placeholder="e.g., SOX, HIPAA, GDPR"
          className={inputClass}
        />
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, delay: 0.2 }}
        className="flex items-center justify-between rounded-onyx border border-gray-800/80 bg-[#0b0c0d] p-4"
      >
        <div>
          <p className="text-sm font-medium text-white">Enable Policy</p>
          <p className="text-xs text-gray-500">Activate this retention policy immediately</p>
        </div>
        <label className="relative inline-flex cursor-pointer items-center">
          <input
            type="checkbox"
            checked={formData.enabled}
            onChange={(e) => setFormData({ ...formData, enabled: e.target.checked })}
            className="peer sr-only"
          />
          <div className="peer h-6 w-11 rounded-full bg-gray-700 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:border after:border-gray-500 after:bg-white after:transition-all after:content-[''] peer-checked:bg-brass-500 peer-checked:after:translate-x-full peer-checked:after:border-white peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-brass-500/40" />
        </label>
      </motion.div>
    </form>
  </Modal>
);

export default RetentionFormModal;
