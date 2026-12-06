import { motion } from "framer-motion";
import { Button, Modal } from "../ui/StyleComponents";
import { frameworks } from "./complianceHelpers";

const CreateAssessmentModal = ({
  isOpen,
  onClose,
  formData,
  setFormData,
  projectsData,
  onSubmit,
  isPending,
}) => (
  <Modal
    size="lg"
    isOpen={isOpen}
    onClose={onClose}
    title="Create Compliance Assessment"
    footer={
      <>
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button
          type="submit"
          form="assessment-form"
          variant="primary"
          isLoading={isPending}
          disabled={formData.frameworks.length === 0}
        >
          Start Assessment
        </Button>
      </>
    }
  >
    <form id="assessment-form" onSubmit={onSubmit} className="space-y-6">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
      >
        <label className="mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Select Project *
        </label>
        <select
          value={formData.project_id}
          onChange={(e) => setFormData({ ...formData, project_id: e.target.value })}
          className="w-full cursor-pointer appearance-none rounded-onyx border border-gray-800/80 bg-[#0b0c0d] px-4 py-3 text-sm text-white transition-colors focus:border-brass-500/50 focus:outline-none focus:ring-1 focus:ring-brass-500/40"
          required
        >
          <option value="" disabled>
            Choose a project...
          </option>
          {(projectsData?.projects || []).map((project) => (
            <option key={project.id || project._id} value={project.id || project._id}>
              {project.name}
              {project.repository?.url ? ` — ${project.repository.url}` : ""}
            </option>
          ))}
        </select>
        {(!projectsData?.projects || projectsData.projects.length === 0) && (
          <p className="mt-2 text-xs text-orange-300">
            No projects found. Create a project first to run compliance assessments.
          </p>
        )}
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25, delay: 0.1 }}
      >
        <label className="mb-3 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Select Frameworks *
        </label>
        <motion.div
          initial="hidden"
          animate="visible"
          variants={{
            visible: { transition: { staggerChildren: 0.04 } },
          }}
          className="grid grid-cols-2 gap-3"
        >
          {frameworks.map((framework) => {
            const selected = formData.frameworks.includes(framework.id);
            return (
              <motion.div
                key={framework.id}
                variants={{
                  hidden: { opacity: 0, scale: 0.95 },
                  visible: { opacity: 1, scale: 1 },
                }}
              >
                <button
                  type="button"
                  onClick={() => {
                    const newFrameworks = selected
                      ? formData.frameworks.filter((f) => f !== framework.id)
                      : [...formData.frameworks, framework.id];
                    setFormData({ ...formData, frameworks: newFrameworks });
                  }}
                  className={`w-full rounded-onyx border p-4 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] ${
                    selected
                      ? "border-brass-500/50 bg-brass-500/[0.08]"
                      : "border-gray-800/80 bg-[#0b0c0d] hover:border-gray-700"
                  }`}
                >
                  <div className="mb-1 flex items-center gap-2">
                    <span className={`font-medium ${selected ? "text-brass-100" : "text-white"}`}>
                      {framework.name}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500">{framework.description}</p>
                </button>
              </motion.div>
            );
          })}
        </motion.div>
        <p className="mt-2 text-xs text-gray-500">Select at least one framework for assessment</p>
      </motion.div>
    </form>
  </Modal>
);

export default CreateAssessmentModal;
