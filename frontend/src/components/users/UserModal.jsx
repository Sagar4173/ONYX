import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  UserCircleIcon,
  XCircleIcon,
  ComputerDesktopIcon,
  KeyIcon,
  EyeIcon,
} from "@heroicons/react/24/outline";
import api from "../../services/api";
import { getRoleColor, getStatusColor, getStatusIcon } from "./userHelpers.jsx";

const MODAL_TABS = ["profile", "sessions", "tokens", "activity"];

const tabAnim = { hidden: { opacity: 0, x: 5 }, show: { opacity: 1, x: 0 } };
const listAnim = {
  hidden: {},
  show: { transition: { staggerChildren: 0.04 } },
};
const listItem = { hidden: { opacity: 0, x: -5 }, show: { opacity: 1, x: 0 } };

const listRow =
  "rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4 transition-colors hover:border-gray-700";
const statWell = "rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4";

const UserModal = ({ user, isOpen, onClose }) => {
  const [activeTab, setActiveTab] = useState("profile");
  const [userSessions, setUserSessions] = useState([]);
  const [userTokens, setUserTokens] = useState([]);
  const [userActivity, setUserActivity] = useState([]);

  useEffect(() => {
    if (isOpen && user) {
      setActiveTab("profile");
      Promise.all([
        api.get(`/users/${user.id}/sessions`),
        api.get(`/users/${user.id}/api-tokens`),
        api.get(`/users/${user.id}/activity`),
      ]).then(([sessions, tokens, activity]) => {
        setUserSessions(sessions.data.sessions);
        setUserTokens(tokens.data.tokens);
        setUserActivity(activity.data.activities);
      });
    }
  }, [isOpen, user]);

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.97, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.97, y: 10 }}
            transition={{ duration: 0.2 }}
            className="max-h-[90vh] w-full max-w-4xl overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011] shadow-raised"
          >
            <div className="border-b border-gray-800/80 p-6">
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-4">
                  <div className="flex h-12 w-12 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/[0.07]">
                    <UserCircleIcon className="h-6 w-6 text-brass-300" />
                  </div>
                  <div>
                    <h2 className="text-xl font-semibold text-white">{user.full_name}</h2>
                    <p className="text-sm text-gray-500">@{user.username}</p>
                  </div>
                </div>
                <button
                  onClick={onClose}
                  aria-label="Close user details"
                  className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-[#0b0c0d] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                >
                  <XCircleIcon className="h-6 w-6" />
                </button>
              </div>

              <div className="mt-6 rounded-onyx border border-gray-800/80 bg-[#0b0c0d] p-1">
                <nav className="flex space-x-1">
                  {MODAL_TABS.map((tab) => {
                    const active = activeTab === tab;
                    return (
                      <button
                        key={tab}
                        onClick={() => setActiveTab(tab)}
                        className={`relative flex-1 rounded-onyx py-2 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] ${
                          active ? "text-brass-100" : "text-gray-400 hover:text-gray-200"
                        }`}
                      >
                        {active && (
                          <motion.div
                            layoutId="modal-tab"
                            className="absolute inset-0 rounded-onyx border border-brass-500/30 bg-brass-500/[0.08]"
                            initial={false}
                            transition={{ type: "spring", stiffness: 500, damping: 30 }}
                          />
                        )}
                        <span className="relative z-10">
                          {tab.charAt(0).toUpperCase() + tab.slice(1)}
                        </span>
                      </button>
                    );
                  })}
                </nav>
              </div>
            </div>

            <div className="max-h-[60vh] overflow-y-auto p-6">
              <motion.div
                key={activeTab}
                variants={tabAnim}
                initial="hidden"
                animate="show"
                transition={{ duration: 0.15 }}
              >
                {activeTab === "profile" && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 gap-4">
                      <div className={statWell}>
                        <label className="mb-1 flex items-center gap-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          <EyeIcon className="h-3.5 w-3.5" /> Email
                        </label>
                        <p className="text-white">{user.email}</p>
                      </div>
                      <div className={statWell}>
                        <label className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Role
                        </label>
                        <span
                          className={`inline-block rounded-onyx border px-2 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getRoleColor(user.role)}`}
                        >
                          {user.role.replace("_", " ")}
                        </span>
                      </div>
                      <div className={statWell}>
                        <label className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Status
                        </label>
                        <span
                          className={`inline-flex items-center space-x-1 rounded-onyx border px-2 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${getStatusColor(user.status)}`}
                        >
                          {getStatusIcon(user.status)}
                          <span>{user.status.replace("_", " ")}</span>
                        </span>
                      </div>
                      <div className={statWell}>
                        <label className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                          Organization
                        </label>
                        <p className="text-white">{user.organization || "Not specified"}</p>
                      </div>
                    </div>
                  </div>
                )}

                {activeTab === "sessions" && (
                  <motion.div
                    className="space-y-3"
                    variants={listAnim}
                    initial="hidden"
                    animate="show"
                  >
                    {userSessions.map((session) => (
                      <motion.div key={session.session_id} variants={listItem} className={listRow}>
                        <div className="flex items-center justify-between">
                          <div className="flex items-center space-x-3">
                            <ComputerDesktopIcon className="h-5 w-5 text-brass-300" />
                            <div>
                              <p className="text-sm text-white">{session.ip_address}</p>
                              <p className="max-w-xs truncate text-xs text-gray-500">
                                {session.user_agent}
                              </p>
                            </div>
                          </div>
                          <button className="text-sm font-medium text-red-300 transition-colors hover:text-red-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]">
                            Revoke
                          </button>
                        </div>
                      </motion.div>
                    ))}
                  </motion.div>
                )}

                {activeTab === "tokens" && (
                  <motion.div
                    className="space-y-3"
                    variants={listAnim}
                    initial="hidden"
                    animate="show"
                  >
                    {userTokens.map((token) => (
                      <motion.div key={token.token_id} variants={listItem} className={listRow}>
                        <div className="flex items-center justify-between">
                          <div className="flex items-center space-x-3">
                            <KeyIcon className="h-5 w-5 text-brass-300" />
                            <div>
                              <p className="text-sm text-white">{token.name}</p>
                              <p className="font-mono text-xs text-gray-500">{token.prefix}...</p>
                            </div>
                          </div>
                          <button className="text-sm font-medium text-red-300 transition-colors hover:text-red-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]">
                            Revoke
                          </button>
                        </div>
                      </motion.div>
                    ))}
                  </motion.div>
                )}

                {activeTab === "activity" && (
                  <motion.div
                    className="space-y-3"
                    variants={listAnim}
                    initial="hidden"
                    animate="show"
                  >
                    {userActivity.map((activity) => (
                      <motion.div key={activity.id} variants={listItem} className={listRow}>
                        <div className="flex items-center space-x-3">
                          <span
                            className={`h-2 w-2 flex-shrink-0 rounded-full ${
                              activity.type === "login"
                                ? "bg-green-400"
                                : activity.type === "logout"
                                  ? "bg-gray-400"
                                  : "bg-red-400"
                            }`}
                          />
                          <div>
                            <p className="text-sm text-white">
                              {activity.type} from {activity.ip_address}
                            </p>
                            <p className="text-xs text-gray-500">
                              {new Date(activity.timestamp).toLocaleString()}
                            </p>
                          </div>
                        </div>
                      </motion.div>
                    ))}
                  </motion.div>
                )}
              </motion.div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export default UserModal;
