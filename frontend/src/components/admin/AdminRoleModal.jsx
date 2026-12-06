import { motion, AnimatePresence } from "framer-motion";
import { useMutation } from "@tanstack/react-query";
import { adminAPI } from "../../services/api";
import { useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";

const roles = ["admin", "security_manager", "developer", "viewer"];

const AdminRoleModal = ({ user, onClose }) => {
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: ({ userId, role }) => adminAPI.updateUserRole(userId, role),
    onSuccess: () => {
      toast.success("User role updated successfully");
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      queryClient.invalidateQueries({ queryKey: ["admin-dashboard-stats"] });
      onClose();
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to update role");
    },
  });

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
        onClick={onClose}
      >
        <motion.div
          initial={{ opacity: 0, scale: 0.97, y: 16 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.97, y: 16 }}
          transition={{ type: "spring", damping: 28, stiffness: 320 }}
          className="w-full max-w-md rounded-panel border border-gray-800 bg-[#0e1011] p-6 shadow-panel"
          onClick={(e) => e.stopPropagation()}
        >
          <h3 className="font-display text-xl tracking-tight text-white">Change User Role</h3>
          <p className="mt-2 text-sm text-gray-400">
            Updating role for <span className="font-medium text-white">{user.username}</span>
          </p>
          <div className="mt-5 mb-6 space-y-2">
            {roles.map((role) => (
              <button
                key={role}
                onClick={() => mutation.mutate({ userId: user.id, role })}
                disabled={mutation.isPending}
                className={`w-full rounded-onyx border p-3 text-left text-sm transition-colors disabled:opacity-60 ${
                  user.role === role
                    ? "border-brass-500/40 bg-brass-500/10 text-white"
                    : "border-gray-800 text-gray-400 hover:border-gray-700 hover:text-white"
                }`}
              >
                <span className="capitalize">{role.replace("_", " ")}</span>
              </button>
            ))}
          </div>
          <button
            onClick={onClose}
            className="w-full rounded-onyx py-2 text-sm text-gray-400 transition-colors hover:text-white"
          >
            Cancel
          </button>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
};

export default AdminRoleModal;
