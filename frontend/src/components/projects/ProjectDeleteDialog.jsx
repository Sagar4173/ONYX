import { useState } from "react";
import DeleteProjectModal from "./DeleteProjectModal";

/**
 * Compatibility wrapper for older callers. All project deletions now use the
 * same typed-name + DELETE confirmation dialog as the project detail page.
 */
const ProjectDeleteDialog = ({ project, isOpen, onClose, onConfirm, isLoading }) => {
  const [deleteConfirmText, setDeleteConfirmText] = useState("");
  return (
    <DeleteProjectModal
      isOpen={isOpen}
      onClose={() => {
        setDeleteConfirmText("");
        onClose?.();
      }}
      projectName={project?.name || ""}
      totalScans={project?.total_scans ?? project?.stats?.total_scans ?? project?.scan_count ?? 0}
      deleteConfirmText={deleteConfirmText}
      setDeleteConfirmText={setDeleteConfirmText}
      onConfirm={onConfirm}
      isPending={isLoading}
    />
  );
};

export default ProjectDeleteDialog;
