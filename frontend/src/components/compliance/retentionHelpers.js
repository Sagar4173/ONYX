import {
  DocumentTextIcon,
  ShieldCheckIcon,
  FolderIcon,
  ExclamationTriangleIcon,
  CheckCircleIcon,
  ArchiveBoxIcon,
  UserIcon,
} from "@heroicons/react/24/outline";

export const policyTypes = [
  { value: "scan_results", label: "Scan Results", icon: DocumentTextIcon },
  { value: "audit_logs", label: "Audit Logs", icon: ShieldCheckIcon },
  { value: "user_sessions", label: "User Sessions", icon: UserIcon },
  { value: "notifications", label: "Notifications", icon: FolderIcon },
  { value: "temporary_files", label: "Temporary Files", icon: ExclamationTriangleIcon },
  { value: "archived_reports", label: "Archived Reports", icon: CheckCircleIcon },
  { value: "compliance_reports", label: "Compliance Reports", icon: ArchiveBoxIcon },
];

export const retentionActions = [
  {
    value: "delete",
    label: "Delete",
    color: "text-red-400",
    description: "Permanently delete data",
  },
  {
    value: "archive",
    label: "Archive",
    color: "text-brass-300",
    description: "Move to archive storage",
  },
  {
    value: "compress",
    label: "Compress",
    color: "text-green-400",
    description: "Compress and store",
  },
  {
    value: "anonymize",
    label: "Anonymize",
    color: "text-yellow-400",
    description: "Remove PII and retain",
  },
];

export const getActionColor = (action) => {
  const actionConfig = retentionActions.find((a) => a.value === action);
  return actionConfig?.color || "text-gray-400";
};

export const getProcessedCount = (result) =>
  result?.execution_result?.processed_count ?? result?.items_processed ?? 0;

export const formatDate = (dateString) => new Date(dateString).toLocaleString();
