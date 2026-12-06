import {
  CheckCircleIcon,
  XCircleIcon,
  ExclamationTriangleIcon,
  ClockIcon,
  UserCircleIcon,
} from "@heroicons/react/24/outline";

export const getRoleColor = (role) => {
  switch (role) {
    case "admin":
      return "border-red-500/30 bg-red-500/[0.08] text-red-300";
    case "security_manager":
      return "border-orange-500/30 bg-orange-500/[0.08] text-orange-300";
    case "developer":
      return "border-brass-500/30 bg-brass-500/[0.08] text-brass-200";
    case "viewer":
      return "border-gray-700 bg-gray-800/40 text-gray-300";
    default:
      return "border-gray-700 bg-gray-800/40 text-gray-300";
  }
};

export const getStatusColor = (status) => {
  switch (status) {
    case "active":
      return "border-green-500/30 bg-green-500/[0.08] text-green-300";
    case "inactive":
      return "border-gray-700 bg-gray-800/40 text-gray-300";
    case "suspended":
      return "border-red-500/30 bg-red-500/[0.08] text-red-300";
    case "pending_verification":
      return "border-orange-500/30 bg-orange-500/[0.08] text-orange-300";
    default:
      return "border-gray-700 bg-gray-800/40 text-gray-300";
  }
};

export const getStatusIcon = (status) => {
  switch (status) {
    case "active":
      return <CheckCircleIcon className="w-4 h-4" />;
    case "inactive":
      return <XCircleIcon className="w-4 h-4" />;
    case "suspended":
      return <ExclamationTriangleIcon className="w-4 h-4" />;
    case "pending_verification":
      return <ClockIcon className="w-4 h-4" />;
    default:
      return <UserCircleIcon className="w-4 h-4" />;
  }
};
