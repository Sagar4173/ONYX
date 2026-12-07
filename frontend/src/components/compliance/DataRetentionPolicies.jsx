import { motion } from "framer-motion";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { PlusIcon, ArchiveBoxIcon, ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import { enterpriseAPI } from "../../services/api";
import { EmptyState } from "../ui/StyleComponents";
import { PageContainer, PageHeader } from "../../layouts";
import RetentionPolicyCard from "./RetentionPolicyCard";
import RetentionFormModal from "./RetentionFormModal";
import RetentionConfirmDialog from "./RetentionConfirmDialog";
import { getProcessedCount } from "./retentionHelpers";

const INITIAL_FORM = {
  policy_type: "scan_results",
  retention_days: 365,
  action: "archive",
  enabled: true,
  compliance_requirement: "",
};

const DataRetentionPolicies = () => {
  const queryClient = useQueryClient();
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingPolicy, setEditingPolicy] = useState(null);
  const [formData, setFormData] = useState(INITIAL_FORM);
  const [confirmDialog, setConfirmDialog] = useState(null);

  const {
    data: policiesData,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["retentionPolicies"],
    queryFn: () => enterpriseAPI.getRetentionPolicies(),
  });

  const createPolicyMutation = useMutation({
    mutationFn: enterpriseAPI.createRetentionPolicy,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["retentionPolicies"] });
      toast.success("Retention policy created successfully");
      setShowCreateModal(false);
      setFormData(INITIAL_FORM);
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to create policy");
    },
  });

  const updatePolicyMutation = useMutation({
    mutationFn: ({ id, data }) => enterpriseAPI.updateRetentionPolicy(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["retentionPolicies"] });
      toast.success("Retention policy updated successfully");
      setEditingPolicy(null);
      setShowCreateModal(false);
      setFormData(INITIAL_FORM);
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to update policy");
    },
  });

  const deletePolicyMutation = useMutation({
    mutationFn: enterpriseAPI.deleteRetentionPolicy,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["retentionPolicies"] });
      toast.success("Retention policy deleted successfully");
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to delete policy");
    },
  });

  const executePolicyMutation = useMutation({
    mutationFn: enterpriseAPI.executeRetentionPolicy,
    onSuccess: (data) => {
      toast.success(`Policy executed: ${getProcessedCount(data)} items processed`);
      queryClient.invalidateQueries({ queryKey: ["retentionPolicies"] });
    },
    onError: (error) => {
      toast.error(error.response?.data?.detail || "Failed to execute policy");
    },
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    if (editingPolicy) {
      updatePolicyMutation.mutate({ id: editingPolicy.id, data: formData });
    } else {
      createPolicyMutation.mutate(formData);
    }
  };

  const handleEdit = (policy) => {
    setEditingPolicy(policy);
    setFormData({
      policy_type: policy.policy_type,
      retention_days: policy.retention_days,
      action: policy.action,
      enabled: policy.enabled,
      compliance_requirement: policy.compliance_requirement || "",
    });
    setShowCreateModal(true);
  };

  const handleDelete = (policyId) => {
    setConfirmDialog({
      title: "Delete Policy",
      message: "Are you sure you want to delete this retention policy?",
      onConfirm: () => deletePolicyMutation.mutate(policyId),
    });
  };

  const handleExecute = (policyId) => {
    setConfirmDialog({
      title: "Execute Policy",
      message: "Execute this retention policy now?",
      onConfirm: () => executePolicyMutation.mutate(policyId),
    });
  };

  const closeModal = () => {
    setShowCreateModal(false);
    setEditingPolicy(null);
    setFormData(INITIAL_FORM);
  };

  return (
    <PageContainer>
      <div className="max-w-7xl mx-auto">
        <PageHeader
          title="Data Retention Policies"
          description="Automated data lifecycle management with compliance support"
          icon={ArchiveBoxIcon}
          breadcrumb={["Data Retention"]}
          actions={
            <button
              onClick={() => {
                setEditingPolicy(null);
                setFormData(INITIAL_FORM);
                setShowCreateModal(true);
              }}
              className="flex items-center gap-2 rounded-onyx bg-brass-400 px-4 py-2.5 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/50 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] lg:px-6 lg:py-3 lg:text-base"
            >
              <PlusIcon className="w-4 h-4 lg:w-5 lg:h-5" />
              <span>Create Policy</span>
            </button>
          }
        />

        <motion.div
          initial="hidden"
          animate="visible"
          variants={{
            visible: { transition: { staggerChildren: 0.06 } },
          }}
          className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8"
        >
          {isError ? (
            <motion.div
              variants={{
                hidden: { opacity: 0 },
                visible: { opacity: 1 },
              }}
              className="col-span-2 rounded-panel border border-gray-800/80 bg-[#0e1011] p-12 text-center"
            >
              <div className="mb-4 inline-flex rounded-full border border-red-500/20 bg-red-500/[0.06] p-4">
                <ExclamationTriangleIcon className="h-8 w-8 text-red-300" />
              </div>
              <p className="mb-4 text-sm text-gray-400">Failed to load retention policies</p>
              <button
                type="button"
                onClick={() => refetch()}
                className="rounded-onyx border border-brass-500/40 bg-brass-500/[0.08] px-4 py-2 text-sm font-medium text-brass-200 transition-colors hover:bg-brass-500/[0.14] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
              >
                Try Again
              </button>
            </motion.div>
          ) : isLoading ? (
            <motion.div
              variants={{
                hidden: { opacity: 0 },
                visible: { opacity: 1 },
              }}
              className="col-span-2 rounded-panel border border-gray-800/80 bg-[#0e1011] p-12 text-center"
            >
              <div className="mx-auto mb-4 h-12 w-12 animate-spin rounded-full border-2 border-gray-800 border-b-brass-400" />
              <p className="text-sm text-gray-400">Loading retention policies...</p>
            </motion.div>
          ) : !policiesData?.policies?.length ? (
            <motion.div
              variants={{
                hidden: { opacity: 0 },
                visible: { opacity: 1 },
              }}
              className="col-span-2 rounded-panel border border-gray-800/80 bg-[#0e1011]"
            >
              <EmptyState
                icon={<ArchiveBoxIcon className="h-12 w-12" />}
                title="No retention policies found"
                description="Create your first policy to get started"
              />
            </motion.div>
          ) : (
            policiesData.policies.map((policy) => (
              <motion.div
                key={policy.id}
                variants={{
                  hidden: { opacity: 0, y: 15 },
                  visible: { opacity: 1, y: 0 },
                }}
              >
                <RetentionPolicyCard
                  policy={policy}
                  onExecute={handleExecute}
                  onEdit={handleEdit}
                  onDelete={handleDelete}
                  isExecuting={executePolicyMutation.isPending}
                  isDeleting={deletePolicyMutation.isPending}
                />
              </motion.div>
            ))
          )}
        </motion.div>

        <RetentionFormModal
          isOpen={showCreateModal}
          onClose={closeModal}
          formData={formData}
          setFormData={setFormData}
          editingPolicy={editingPolicy}
          onSubmit={handleSubmit}
          isPending={createPolicyMutation.isPending || updatePolicyMutation.isPending}
        />

        <RetentionConfirmDialog
          confirmDialog={confirmDialog}
          onClose={() => setConfirmDialog(null)}
        />
      </div>
    </PageContainer>
  );
};

export default DataRetentionPolicies;
