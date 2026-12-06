import { ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { Modal, Button } from "../ui/StyleComponents";

const ProjectDeleteDialog = ({ project, isOpen, onClose, onConfirm, isLoading }) => {
  return (
    <Modal size="sm" isOpen={isOpen} onClose={onClose} title="">
      <div className="text-center">
        <div className="mx-auto mb-4 inline-flex rounded-onyx border border-red-500/25 bg-red-500/[0.07] p-4">
          <ExclamationTriangleIcon className="h-8 w-8 text-red-300" />
        </div>
        <h3 className="mb-2 font-display text-lg tracking-tight text-white">Delete Project</h3>
        <p className="text-gray-400 text-sm mb-1">
          Are you sure you want to delete{" "}
          <span className="text-white font-medium">{project?.name}</span>?
        </p>
        <p className="text-gray-500 text-xs mb-6">
          This action cannot be undone. All scan data, reports, and configurations will be
          permanently removed.
        </p>
        <div className="flex items-center justify-center gap-3">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" onClick={onConfirm} isLoading={isLoading}>
            Delete
          </Button>
        </div>
      </div>
    </Modal>
  );
};

export default ProjectDeleteDialog;
