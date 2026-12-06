import { motion } from "framer-motion";
import {
  UsersIcon,
  UserCircleIcon,
  EyeIcon,
  PencilIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import { getRoleColor, getStatusColor, getStatusIcon } from "./userHelpers.jsx";
import { LoadingState, EmptyState, ErrorState } from "../../layouts";

const rowAnim = {
  hidden: { opacity: 0, x: -10 },
  show: { opacity: 1, x: 0 },
};

const actionButton =
  "rounded p-1 text-gray-500 transition-colors hover:bg-[#0b0c0d] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]";

const UserTable = ({
  usersData,
  usersLoading,
  usersError,
  selectedUsers,
  onSelectAll,
  onSelectUser,
  onViewUser,
  onRetry,
}) => {
  if (usersLoading) {
    return <LoadingState message="Loading users..." cards={3} />;
  }

  if (usersError) {
    return (
      <ErrorState
        title="Failed to Load Users"
        message={usersError?.message || "An error occurred while fetching users."}
        onRetry={onRetry}
      />
    );
  }

  if (!usersData?.users?.length) {
    return <EmptyState icon={<UsersIcon className="h-12 w-12" />} title="No Users Found" />;
  }

  return (
    <div className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead className="border-b border-gray-800/80">
            <tr>
              <th className="p-4 text-left">
                <input
                  type="checkbox"
                  checked={
                    selectedUsers.length === usersData.users.length && usersData.users.length > 0
                  }
                  onChange={onSelectAll}
                  className="h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] accent-brass-400"
                />
              </th>
              {["User", "Role", "Status", "Last Login", "Actions"].map((label) => (
                <th
                  key={label}
                  className="p-4 text-left font-mono text-[10px] uppercase tracking-eyebrow text-gray-500"
                >
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <motion.tbody
            initial="hidden"
            animate="show"
            variants={{ hidden: {}, show: { transition: { staggerChildren: 0.03 } } }}
            className="divide-y divide-gray-800/60"
          >
            {usersData.users.map((user) => (
              <motion.tr
                key={user.id}
                variants={rowAnim}
                className="transition-colors hover:bg-white/[0.015]"
              >
                <td className="p-4">
                  <input
                    type="checkbox"
                    checked={selectedUsers.includes(user.id)}
                    onChange={() => onSelectUser(user.id)}
                    className="h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] accent-brass-400"
                  />
                </td>
                <td className="p-4">
                  <div className="flex items-center space-x-3">
                    <div className="flex h-8 w-8 items-center justify-center rounded-onyx border border-brass-500/20 bg-brass-500/[0.07]">
                      <UserCircleIcon className="h-4 w-4 text-brass-300" />
                    </div>
                    <div>
                      <p className="font-medium text-white">{user.full_name}</p>
                      <p className="text-sm text-gray-500">{user.email}</p>
                    </div>
                  </div>
                </td>
                <td className="p-4">
                  <span
                    className={`inline-block rounded-onyx border px-2 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getRoleColor(user.role)}`}
                  >
                    {user.role.replace("_", " ")}
                  </span>
                </td>
                <td className="p-4">
                  <span
                    className={`inline-flex items-center space-x-1 rounded-onyx border px-2 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getStatusColor(user.status)}`}
                  >
                    {getStatusIcon(user.status)}
                    <span>{user.status.replace("_", " ")}</span>
                  </span>
                </td>
                <td className="p-4">
                  <span className="text-sm text-gray-400">
                    {user.last_login ? new Date(user.last_login).toLocaleDateString() : "Never"}
                  </span>
                </td>
                <td className="p-4">
                  <div className="flex space-x-2">
                    <button
                      onClick={() => onViewUser(user)}
                      className={actionButton}
                      title="View user"
                      aria-label="View user"
                    >
                      <EyeIcon className="h-4 w-4" />
                    </button>
                    <button className={actionButton} title="Edit user" aria-label="Edit user">
                      <PencilIcon className="h-4 w-4" />
                    </button>
                    <button
                      className={`${actionButton} hover:text-red-300`}
                      title="Delete user"
                      aria-label="Delete user"
                    >
                      <TrashIcon className="h-4 w-4" />
                    </button>
                  </div>
                </td>
              </motion.tr>
            ))}
          </motion.tbody>
        </table>
      </div>
    </div>
  );
};

export default UserTable;
