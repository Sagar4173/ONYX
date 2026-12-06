import { motion, AnimatePresence } from "framer-motion";
import { useState, useEffect } from "react";
import { useParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { projectsAPI } from "../../services/api";

const inputClasses =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30";

const Panel = ({ title, description, children, defaultExpanded = true }) => {
  const [expanded, setExpanded] = useState(defaultExpanded);
  return (
    <div className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center justify-between px-5 py-4 text-left transition-colors hover:bg-white/[0.015] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        aria-expanded={expanded}
      >
        <div>
          <h4 className="font-display text-lg text-white">{title}</h4>
          {description && <p className="mt-0.5 text-sm text-gray-500">{description}</p>}
        </div>
        <svg
          className={`h-4 w-4 text-gray-600 transition-transform ${expanded ? "rotate-180" : ""}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          aria-hidden="true"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            key="content"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="border-t border-gray-800/80 px-5 pb-5 pt-4">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

const SettingsTab = () => {
  const { projectId } = useParams();
  const queryClient = useQueryClient();
  const { data: project } = useQuery({ queryKey: ["project", projectId], enabled: !!projectId });

  const [form, setForm] = useState({
    name: "",
    description: "",
    priority: "medium",
    status: "active",
    category: "other",
  });

  useEffect(() => {
    if (project) {
      setForm({
        name: project.name || "",
        description: project.description || "",
        priority: project.priority || "medium",
        status: project.status || "active",
        category: project.category || "other",
      });
    }
  }, [project]);

  const updateMutation = useMutation({
    mutationFn: (data) => projectsAPI.updateProject(projectId, data),
    onSuccess: () => {
      toast.success("Settings saved");
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    },
    onError: (err) => toast.error(err.message || "Failed to save"),
  });

  const handleSave = (section) => updateMutation.mutate(section);

  if (!project) return null;

  return (
    <div className="max-w-2xl space-y-4">
      <Panel title="General" description="Basic project information" defaultExpanded={true}>
        <div className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          {["name", "category", "priority", "status"].map((field) => (
            <div key={field}>
              <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                {field}
              </label>
              {field === "name" ? (
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                  className={inputClasses}
                />
              ) : (
                <select
                  value={form[field]}
                  onChange={(e) => setForm((f) => ({ ...f, [field]: e.target.value }))}
                  className={`${inputClasses} cursor-pointer [&>option]:bg-[#0e1011]`}
                >
                  {(field === "category"
                    ? [
                        "web_application",
                        "api_service",
                        "mobile_app",
                        "microservice",
                        "library",
                        "infrastructure",
                        "other",
                      ]
                    : field === "priority"
                      ? ["low", "medium", "high", "critical"]
                      : ["active", "inactive", "archived"]
                  ).map((opt) => (
                    <option key={opt} value={opt}>
                      {opt.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}
                    </option>
                  ))}
                </select>
              )}
            </div>
          ))}
        </div>
        <div className="mb-4">
          <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            Description
          </label>
          <textarea
            value={form.description}
            onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
            rows={3}
            className={`${inputClasses} resize-none`}
          />
        </div>
        <button
          onClick={() =>
            handleSave({
              name: form.name,
              description: form.description,
              priority: form.priority,
              status: form.status,
              category: form.category,
            })
          }
          disabled={updateMutation.isPending}
          className="rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:opacity-50"
        >
          {updateMutation.isPending ? "Saving..." : "Save changes"}
        </button>
      </Panel>

      <Panel
        title="Danger Zone"
        description="Irreversible destructive actions"
        defaultExpanded={false}
      >
        <div className="rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-4">
          <p className="text-sm font-medium text-red-300">Delete this project</p>
          <p className="mt-1 text-sm text-red-200/60">
            Permanently remove this project and all associated scans, reports, and data.
          </p>
          <button
            onClick={() => document.dispatchEvent(new CustomEvent("open-delete-modal"))}
            className="mt-4 rounded-onyx border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-300 transition-colors hover:bg-red-500/15"
          >
            Delete Project
          </button>
        </div>
      </Panel>
    </div>
  );
};

export default SettingsTab;
