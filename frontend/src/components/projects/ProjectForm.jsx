import { motion } from "framer-motion";
import { useReducer, useEffect } from "react";
import { useMutation, useQueryClient, useQuery } from "@tanstack/react-query";
import { XMarkIcon, PlusIcon } from "@heroicons/react/24/outline";
import { toast } from "react-hot-toast";
import { Modal, Button } from "../ui/StyleComponents";
import { projectsAPI } from "../../services/api";

const INITIAL_STATE = {
  name: "",
  description: "",
  category: "other",
  priority: "medium",
  repository: { url: "", branch: "main", access_token: "", scan_paths: ["/"], exclude_paths: [] },
  scan_config: {
    enabled_scanners: ["sast", "secrets"],
    auto_scan_on_push: false,
    scan_timeout_minutes: 60,
    fail_on_critical: false,
  },
  tags: [],
};

function formReducer(state, action) {
  switch (action.type) {
    case "SET_FIELD":
      return { ...state, [action.field]: action.value };
    case "SET_REPO_FIELD":
      return { ...state, repository: { ...state.repository, [action.field]: action.value } };
    case "SET_SCAN_FIELD":
      return { ...state, scan_config: { ...state.scan_config, [action.field]: action.value } };
    case "TOGGLE_SCANNER":
      return {
        ...state,
        scan_config: {
          ...state.scan_config,
          enabled_scanners: state.scan_config.enabled_scanners.includes(action.scanner)
            ? state.scan_config.enabled_scanners.filter((s) => s !== action.scanner)
            : [...state.scan_config.enabled_scanners, action.scanner],
        },
      };
    case "ADD_TAG":
      if (!action.tag.trim() || state.tags.includes(action.tag.trim())) return state;
      return { ...state, tags: [...state.tags, action.tag.trim()] };
    case "REMOVE_TAG":
      return { ...state, tags: state.tags.filter((t) => t !== action.tag) };
    case "RESET":
      return { ...INITIAL_STATE };
    case "LOAD_PROJECT":
      return {
        ...INITIAL_STATE,
        name: action.project.name || "",
        description: action.project.description || "",
        category: action.project.category || "other",
        priority: action.project.priority || "medium",
        repository: {
          url: action.project.repository_url || "",
          branch: action.project.repository?.branch || "main",
          access_token: "",
          scan_paths: action.project.repository?.scan_paths || ["/"],
          exclude_paths: action.project.repository?.exclude_paths || [],
        },
        scan_config: {
          enabled_scanners: action.project.scan_config?.enabled_scanners || ["sast", "secrets"],
          auto_scan_on_push: action.project.scan_config?.auto_scan_on_push || false,
          scan_timeout_minutes: action.project.scan_config?.scan_timeout_minutes || 60,
          fail_on_critical: action.project.scan_config?.fail_on_critical || false,
        },
        tags: action.project.tags || [],
      };
    default:
      return state;
  }
}

const scanners = [
  { value: "sast", label: "SAST", description: "Static code analysis" },
  { value: "secrets", label: "Secrets", description: "Credential detection" },
  { value: "dependency", label: "Dependencies", description: "Vulnerable packages" },
  { value: "container", label: "Container", description: "Image scanning" },
  { value: "iac", label: "IaC", description: "Infrastructure as Code" },
];

const inputClasses =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 transition-colors";

const labelClasses = "mb-2 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500";

const Section = ({ title, children }) => (
  <div className="border-t border-gray-800/80 pt-5 first:border-t-0 first:pt-0">
    <h3 className="mb-4 font-display text-lg text-white">{title}</h3>
    {children}
  </div>
);

const ProjectForm = ({ isOpen, onClose, project, onSuccess }) => {
  const [state, dispatch] = useReducer(formReducer, INITIAL_STATE);
  const queryClient = useQueryClient();

  const { data: templates } = useQuery({
    queryKey: ["projectTemplates"],
    queryFn: projectsAPI.getTemplateCategories,
  });

  useEffect(() => {
    if (project) {
      dispatch({ type: "LOAD_PROJECT", project });
    } else {
      dispatch({ type: "RESET" });
    }
  }, [project, isOpen]);

  const mutation = useMutation({
    mutationFn: project
      ? (data) => projectsAPI.updateProject(project.id, data)
      : (data) => projectsAPI.createProject(data),
    onSuccess: (data) => {
      toast.success(project ? "Project updated successfully!" : "Project created successfully!");
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      queryClient.invalidateQueries({ queryKey: ["projectAnalytics"] });
      onSuccess?.(data);
      onClose();
    },
    onError: (error) => {
      toast.error(error.message || `Failed to ${project ? "update" : "create"} project`);
    },
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!state.name.trim() || !state.repository.url.trim()) {
      toast.error("Project name and repository URL are required");
      return;
    }
    mutation.mutate(state);
  };

  return (
    <Modal size="xl" isOpen={isOpen} onClose={onClose} title="">
      <div className="mb-6 flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/[0.07]">
            <PlusIcon className="h-5 w-5 text-brass-300" />
          </div>
          <div>
            <h2 className="font-display text-2xl text-white">
              {project ? "Edit Project" : "Create New Project"}
            </h2>
            <p className="text-sm text-gray-500">
              {project ? "Update project configuration" : "Set up a new security scanning project"}
            </p>
          </div>
        </div>
        <button
          onClick={onClose}
          aria-label="Close"
          className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          <XMarkIcon className="h-5 w-5" />
        </button>
      </div>

      <motion.form
        initial="hidden"
        animate="visible"
        variants={{
          visible: { transition: { staggerChildren: 0.05 } },
        }}
        onSubmit={handleSubmit}
        className="space-y-6"
      >
        <motion.div variants={{ hidden: { opacity: 0, y: 8 }, visible: { opacity: 1, y: 0 } }}>
          <Section title="Basic Information">
            <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className={labelClasses}>
                  Project name <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  value={state.name}
                  onChange={(e) =>
                    dispatch({ type: "SET_FIELD", field: "name", value: e.target.value })
                  }
                  placeholder="My Awesome Project"
                  className={inputClasses}
                  required
                />
              </div>
              <div>
                <label className={labelClasses}>Category</label>
                <select
                  value={state.category}
                  onChange={(e) =>
                    dispatch({ type: "SET_FIELD", field: "category", value: e.target.value })
                  }
                  className={`${inputClasses} cursor-pointer [&>option]:bg-[#0e1011]`}
                >
                  {templates?.categories?.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="mb-4">
              <label className={labelClasses}>Description</label>
              <textarea
                value={state.description}
                onChange={(e) =>
                  dispatch({ type: "SET_FIELD", field: "description", value: e.target.value })
                }
                placeholder="Describe your project..."
                rows={3}
                className={`${inputClasses} resize-none`}
              />
            </div>
            <div>
              <label className={labelClasses}>Priority</label>
              <select
                value={state.priority}
                onChange={(e) =>
                  dispatch({ type: "SET_FIELD", field: "priority", value: e.target.value })
                }
                className={`${inputClasses} cursor-pointer [&>option]:bg-[#0e1011]`}
              >
                {templates?.priorities?.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
          </Section>
        </motion.div>

        <motion.div variants={{ hidden: { opacity: 0, y: 8 }, visible: { opacity: 1, y: 0 } }}>
          <Section title="Repository">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="md:col-span-2">
                <label className={labelClasses}>
                  Repository URL <span className="text-red-400">*</span>
                </label>
                <input
                  type="url"
                  value={state.repository.url}
                  onChange={(e) =>
                    dispatch({ type: "SET_REPO_FIELD", field: "url", value: e.target.value })
                  }
                  placeholder="https://github.com/org/project"
                  required
                  className={inputClasses}
                />
              </div>
              <div>
                <label className={labelClasses}>Branch</label>
                <input
                  type="text"
                  value={state.repository.branch}
                  onChange={(e) =>
                    dispatch({ type: "SET_REPO_FIELD", field: "branch", value: e.target.value })
                  }
                  className={inputClasses}
                />
              </div>
              <div>
                <label className={labelClasses}>Access token</label>
                <input
                  type="password"
                  value={state.repository.access_token}
                  onChange={(e) =>
                    dispatch({
                      type: "SET_REPO_FIELD",
                      field: "access_token",
                      value: e.target.value,
                    })
                  }
                  placeholder="Optional"
                  autoComplete="off"
                  className={inputClasses}
                />
              </div>
            </div>
          </Section>
        </motion.div>

        <motion.div variants={{ hidden: { opacity: 0, y: 8 }, visible: { opacity: 1, y: 0 } }}>
          <Section title="Security Scanners">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 md:grid-cols-5">
              {scanners.map((scanner) => {
                const isEnabled = state.scan_config.enabled_scanners.includes(scanner.value);
                return (
                  <button
                    key={scanner.value}
                    type="button"
                    onClick={() => dispatch({ type: "TOGGLE_SCANNER", scanner: scanner.value })}
                    className={`rounded-onyx border p-3 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                      isEnabled
                        ? "border-brass-500/40 bg-brass-500/[0.07] text-brass-200"
                        : "border-gray-800 bg-[#0b0c0d] text-gray-400 hover:border-gray-700"
                    }`}
                  >
                    <div className="font-mono text-[10px] uppercase tracking-wider">
                      {scanner.label}
                    </div>
                    <div className="mt-1 text-[10px] leading-snug opacity-60">
                      {scanner.description}
                    </div>
                  </button>
                );
              })}
            </div>
          </Section>
        </motion.div>

        <motion.div variants={{ hidden: { opacity: 0, y: 8 }, visible: { opacity: 1, y: 0 } }}>
          <Section title="Scan Configuration">
            <div className="space-y-3">
              <label className="flex cursor-pointer items-center gap-3">
                <input
                  type="checkbox"
                  checked={state.scan_config.auto_scan_on_push}
                  onChange={(e) =>
                    dispatch({
                      type: "SET_SCAN_FIELD",
                      field: "auto_scan_on_push",
                      value: e.target.checked,
                    })
                  }
                  className="h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
                />
                <span className="text-sm text-gray-300">Auto-scan on push</span>
              </label>
              <label className="flex cursor-pointer items-center gap-3">
                <input
                  type="checkbox"
                  checked={state.scan_config.fail_on_critical}
                  onChange={(e) =>
                    dispatch({
                      type: "SET_SCAN_FIELD",
                      field: "fail_on_critical",
                      value: e.target.checked,
                    })
                  }
                  className="h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
                />
                <span className="text-sm text-gray-300">Fail build on critical findings</span>
              </label>
            </div>
          </Section>
        </motion.div>

        <motion.div variants={{ hidden: { opacity: 0, y: 8 }, visible: { opacity: 1, y: 0 } }}>
          <Section title="Tags">
            <input
              type="text"
              placeholder="Add a tag and press Enter..."
              id="tag-input"
              className={inputClasses}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  const input = e.target;
                  dispatch({ type: "ADD_TAG", tag: input.value });
                  input.value = "";
                }
              }}
            />
            {state.tags.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {state.tags.map((tag) => (
                  <span
                    key={tag}
                    className="inline-flex items-center gap-1.5 rounded-full border border-gray-800 bg-[#0b0c0d] px-2.5 py-1 text-xs text-gray-300"
                  >
                    {tag}
                    <button
                      type="button"
                      onClick={() => dispatch({ type: "REMOVE_TAG", tag })}
                      aria-label={`Remove ${tag}`}
                      className="text-gray-600 transition-colors hover:text-white"
                    >
                      <XMarkIcon className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </Section>
        </motion.div>

        <div className="flex items-center justify-end gap-3 border-t border-gray-800/80 pt-5">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={mutation.isPending}>
            {project ? "Save Changes" : "Create Project"}
          </Button>
        </div>
      </motion.form>
    </Modal>
  );
};

export default ProjectForm;
