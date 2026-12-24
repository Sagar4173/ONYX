import { motion, AnimatePresence } from "framer-motion";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { projectsAPI } from "../../services/api";
import ProjectSetupForm from "./ProjectSetupForm";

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
  const {
    data: project,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsAPI.getProject(projectId),
    enabled: !!projectId,
  });

  if (isLoading) {
    return (
      <p role="status" className="text-sm text-gray-500">
        Loading project settings...
      </p>
    );
  }

  if (error || !project) {
    return (
      <p role="alert" className="text-sm text-red-300">
        Could not load project settings.
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <ProjectSetupForm mode="edit" project={project} embedded />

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
