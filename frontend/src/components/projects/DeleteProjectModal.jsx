import { useEffect, useState } from "react";
import {
  ExclamationTriangleIcon,
  TrashIcon,
  ShieldExclamationIcon,
} from "@heroicons/react/24/outline";
import { Button, Modal } from "../ui/StyleComponents";

const DeleteProjectModal = ({
  isOpen,
  onClose,
  projectName,
  totalScans,
  deleteConfirmText,
  setDeleteConfirmText,
  onConfirm,
  isPending,
}) => {
  const [step, setStep] = useState(1);
  const [nameConfirm, setNameConfirm] = useState("");

  useEffect(() => {
    if (!isOpen) {
      setStep(1);
      setNameConfirm("");
    }
  }, [isOpen]);

  const handleClose = () => {
    setStep(1);
    setNameConfirm("");
    setDeleteConfirmText("");
    onClose();
  };

  const handleDelete = () => {
    if (step === 1) {
      setStep(2);
    } else {
      onConfirm();
    }
  };

  const canProceed = step === 1 ? nameConfirm === projectName : deleteConfirmText === "DELETE";

  return (
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title={step === 1 ? "Delete Project" : "Final Confirmation"}
      size="sm"
    >
      <div className="text-center">
        <div
          className={`mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-full border ${
            step === 1
              ? "border-red-500/25 bg-red-500/[0.07]"
              : "border-orange-500/25 bg-orange-500/[0.07]"
          }`}
        >
          {step === 1 ? (
            <ExclamationTriangleIcon className="h-9 w-9 text-red-300" />
          ) : (
            <ShieldExclamationIcon className="h-9 w-9 text-orange-300" />
          )}
        </div>

        {step === 1 ? (
          <>
            <p className="text-gray-300 font-medium mb-2">
              You are about to delete{" "}
              <span className="text-red-400 font-semibold">"{projectName}"</span>
            </p>
            <p className="text-gray-500 text-sm mb-4">
              This action is irreversible. Proceed with caution.
            </p>

            <div className="mb-6 rounded-onyx border border-red-500/25 bg-red-500/[0.05] p-4 text-left">
              <p className="text-red-300 text-sm font-medium mb-2">This will permanently delete:</p>
              <ul className="text-red-200/80 text-sm space-y-1.5 ml-4">
                <li>The project and all its configuration</li>
                <li>All scan reports and vulnerability findings ({totalScans} scans)</li>
                <li>All webhook events and history</li>
                <li>All team member associations</li>
              </ul>
              <p className="text-red-400 text-sm font-bold mt-3 text-center">
                This cannot be undone!
              </p>
            </div>

            <div className="mb-6">
              <label className="block text-sm text-gray-400 mb-2">
                Type the project name{" "}
                <span className="text-red-400 font-mono font-bold">{projectName}</span> to proceed:
              </label>
              <input
                type="text"
                value={nameConfirm}
                onChange={(e) => setNameConfirm(e.target.value)}
                className="w-full rounded-onyx border border-red-500/30 bg-[#0b0c0d] px-4 py-3 text-center font-mono text-sm text-white placeholder:text-gray-600 focus:border-red-500/50 focus:outline-none focus:ring-1 focus:ring-red-500/30"
                placeholder={projectName}
              />
            </div>

            <div className="flex space-x-3">
              <Button variant="ghost" onClick={handleClose} className="flex-1">
                Cancel
              </Button>
              <Button
                variant="danger"
                disabled={!canProceed}
                onClick={handleDelete}
                className="flex-1"
              >
                Continue <TrashIcon className="w-4 h-4 ml-1.5 inline" />
              </Button>
            </div>
          </>
        ) : (
          <>
            <p className="text-gray-300 font-medium mb-2">Are you absolutely sure?</p>
            <p className="text-gray-500 text-sm mb-6">
              You are about to permanently delete{" "}
              <span className="text-red-400 font-semibold">"{projectName}"</span> with all{" "}
              {totalScans} associated scans.
            </p>

            <div className="mb-6">
              <label className="block text-sm text-gray-400 mb-2">
                Type <span className="text-red-400 font-mono font-bold">DELETE</span> to confirm:
              </label>
              <input
                type="text"
                value={deleteConfirmText}
                onChange={(e) => setDeleteConfirmText(e.target.value)}
                className="w-full rounded-onyx border border-orange-500/30 bg-[#0b0c0d] px-4 py-3 text-center font-mono text-white placeholder:text-gray-600 focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/30"
                placeholder="DELETE"
              />
            </div>

            <div className="flex space-x-3">
              <Button variant="ghost" onClick={handleClose} className="flex-1">
                Cancel
              </Button>
              <Button
                variant="danger"
                isLoading={isPending}
                disabled={!canProceed}
                onClick={handleDelete}
                className="flex-1"
              >
                {isPending ? "Deleting..." : "Delete Forever"}
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
};

export default DeleteProjectModal;
