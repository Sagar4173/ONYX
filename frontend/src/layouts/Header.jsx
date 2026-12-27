/**
 * Header — ONYX global bar.
 *
 * Compact, flat, and functional: search, activity, account. Hairline border,
 * no glass or gradient treatment.
 */
import { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import {
  MagnifyingGlassIcon,
  BellIcon,
  Bars3Icon,
  ChevronDownIcon,
  Cog6ToothIcon,
  ArrowRightOnRectangleIcon,
  UserIcon,
  XMarkIcon,
  ShieldExclamationIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
} from "@heroicons/react/24/outline";
import { useAuth } from "../components/auth";

const SearchBar = ({ onOpen }) => (
  <button
    onClick={onOpen}
    aria-label="Open search"
    className="group flex h-9 min-w-[220px] items-center gap-2.5 rounded-onyx border border-gray-800 bg-transparent px-3 text-gray-500 transition-colors hover:border-gray-700 hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
  >
    <MagnifyingGlassIcon className="h-4 w-4" aria-hidden="true" />
    <span className="flex-1 text-left text-[13px]">Search workspace</span>
    <kbd className="rounded border border-gray-800 px-1.5 py-0.5 font-mono text-[10px] text-gray-600 group-hover:text-gray-500">
      Ctrl K
    </kbd>
  </button>
);

const NotificationsDropdown = ({ notifications = [], onClear, onDismiss, onMarkAllRead }) => {
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    if (!isOpen) return undefined;
    const hasUnread = notifications.some((n) => !n.read);
    if (!hasUnread) return undefined;
    const markRead = setTimeout(() => onMarkAllRead?.(), 0);
    return () => clearTimeout(markRead);
  }, [isOpen, notifications, onMarkAllRead]);

  const unreadCount = notifications.filter((n) => !n.read).length;

  const relativeTime = (date) => {
    const diff = Date.now() - new Date(date).getTime();
    const mins = Math.floor(diff / 60000);
    if (mins < 1) return "Just now";
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    const days = Math.floor(hrs / 24);
    if (days < 7) return `${days}d ago`;
    return new Date(date).toLocaleDateString();
  };

  const getNotificationIcon = (notif) => {
    if (notif.type === "security_alert") {
      const sev = notif.severity;
      if (sev === "critical" || sev === "high") {
        return { icon: ShieldExclamationIcon, color: "text-red-400" };
      }
      return { icon: ExclamationTriangleIcon, color: "text-brass-300" };
    }
    if (notif.type === "scan_update") {
      const msg = notif.message || "";
      if (msg.includes("completed")) return { icon: CheckCircleIcon, color: "text-emerald-400" };
      if (msg.includes("failed")) return { icon: XMarkIcon, color: "text-red-400" };
      if (msg.includes("started")) return { icon: InformationCircleIcon, color: "text-brass-300" };
      return { icon: InformationCircleIcon, color: "text-blue-300" };
    }
    return { icon: InformationCircleIcon, color: "text-gray-400" };
  };

  const handleNotificationClick = (notif) => {
    const { data } = notif;
    const projectId = data?.project_id || data?.projectId;
    const reportId = data?.report_id || data?.reportId;
    if (projectId) {
      setIsOpen(false);
      navigate(`/project/${projectId}`);
    } else if (reportId) {
      setIsOpen(false);
      navigate(`/report/${reportId}`);
    }
  };

  const displayedNotifications = notifications.slice(0, 10);

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        aria-label={`Activity${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
        aria-haspopup="true"
        aria-expanded={isOpen}
        className="relative flex h-9 w-9 items-center justify-center rounded-onyx border border-gray-800 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
      >
        <BellIcon className="h-[18px] w-[18px]" aria-hidden="true" />
        {unreadCount > 0 && (
          <span
            className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-brass-400 ring-2 ring-[#0d0e0f]"
            aria-hidden="true"
          />
        )}
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.12, ease: "easeOut" }}
            className="absolute right-0 mt-2 w-[380px] max-w-[calc(100vw-2rem)] overflow-hidden rounded-panel border border-gray-800 bg-[#111314] shadow-raised"
          >
            <div className="flex items-center justify-between border-b border-gray-800 px-4 py-3">
              <div className="flex items-center gap-2">
                <h3 className="text-[13px] font-semibold text-white">Activity</h3>
                {unreadCount > 0 && (
                  <span className="rounded bg-brass-400/10 px-1.5 py-0.5 font-mono text-[10px] text-brass-300">
                    {unreadCount} new
                  </span>
                )}
              </div>
              {notifications.length > 0 && (
                <button
                  onClick={onClear}
                  className="text-[11px] text-gray-500 transition-colors hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  Clear all
                </button>
              )}
            </div>

            <div className="max-h-[360px] overflow-y-auto">
              {notifications.length === 0 ? (
                <div className="px-5 py-10 text-center">
                  <BellIcon className="mx-auto mb-3 h-5 w-5 text-gray-600" aria-hidden="true" />
                  <p className="text-xs text-gray-400">No activity yet</p>
                  <p className="mt-1 text-[11px] text-gray-600">Live updates appear here</p>
                </div>
              ) : (
                displayedNotifications.map((notif) => {
                  const { icon: Icon, color } = getNotificationIcon(notif);
                  const data = notif.data || {};
                  const navigable = Boolean(
                    data.project_id || data.projectId || data.report_id || data.reportId
                  );
                  return (
                    <div
                      key={notif.id}
                      className={`group flex items-start border-b border-gray-800/60 transition-colors last:border-b-0 hover:bg-white/[0.025] ${
                        !notif.read && notif.type === "security_alert"
                          ? "border-l-2 border-l-red-500/60"
                          : ""
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => handleNotificationClick(notif)}
                        disabled={!navigable}
                        className={`flex min-w-0 flex-1 items-start gap-3 px-4 py-3 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brass-400 ${
                          navigable ? "cursor-pointer" : "cursor-default"
                        }`}
                      >
                        <Icon
                          className={`mt-0.5 h-4 w-4 flex-shrink-0 ${color}`}
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1">
                          <p
                            className={`text-xs leading-relaxed ${
                              notif.read ? "text-gray-400" : "text-gray-200"
                            }`}
                          >
                            {notif.message}
                          </p>
                          <p className="mt-1 font-mono text-[10px] text-gray-600">
                            {relativeTime(notif.timestamp)}
                          </p>
                        </div>
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDismiss?.(notif.id);
                        }}
                        className="mr-3 mt-3 flex-shrink-0 rounded p-1 text-gray-700 opacity-0 transition-all hover:text-gray-300 focus:opacity-100 group-hover:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                        aria-label="Dismiss notification"
                      >
                        <XMarkIcon className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>

            {notifications.length > 10 && (
              <div className="border-t border-gray-800 px-4 py-2.5 text-center">
                <span className="font-mono text-[10px] text-gray-600">
                  +{notifications.length - 10} earlier
                </span>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

const UserMenu = ({ onProfileClick }) => {
  const { user, logout } = useAuth();
  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const getInitials = () => {
    if (!user) return "U";
    const name = user.full_name || user.name || user.email || "";
    const parts = name.split(" ");
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return name.slice(0, 2).toUpperCase() || "U";
  };

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        aria-label={isOpen ? "Close user menu" : "Open user menu"}
        aria-haspopup="true"
        aria-expanded={isOpen}
        className="flex h-9 items-center gap-2 rounded-onyx border border-gray-800 pl-1 pr-2 transition-colors hover:border-gray-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
      >
        {user?.avatar_url ? (
          <img
            src={user.avatar_url}
            alt={user?.full_name || "User"}
            className="h-7 w-7 rounded-md object-cover"
            onError={(e) => {
              e.target.style.display = "none";
              e.target.nextSibling.style.display = "flex";
            }}
          />
        ) : null}
        <span
          className={`flex h-7 w-7 items-center justify-center rounded-md bg-brass-400/10 font-mono text-[11px] font-medium text-brass-300 ${
            user?.avatar_url ? "hidden" : ""
          }`}
        >
          {getInitials()}
        </span>
        <ChevronDownIcon
          className={`h-3.5 w-3.5 text-gray-600 transition-transform ${isOpen ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.12, ease: "easeOut" }}
            className="absolute right-0 mt-2 w-64 overflow-hidden rounded-panel border border-gray-800 bg-[#111314] shadow-raised"
          >
            <div className="border-b border-gray-800 px-4 py-3">
              <p className="truncate text-[13px] font-medium text-white">
                {user?.full_name || user?.name || "User"}
              </p>
              <p className="mt-0.5 truncate text-[11px] text-gray-500">{user?.email}</p>
              <p className="mt-1.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-400/80">
                {user?.role || "Member"}
              </p>
            </div>

            <div className="p-1.5">
              <button
                onClick={() => {
                  setIsOpen(false);
                  onProfileClick?.();
                }}
                className="flex w-full items-center gap-2.5 rounded-onyx px-2.5 py-2 text-left text-xs text-gray-300 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                <UserIcon className="h-4 w-4 text-gray-500" aria-hidden="true" />
                Profile
              </button>
              <Link
                to="/settings"
                onClick={() => setIsOpen(false)}
                className="flex items-center gap-2.5 rounded-onyx px-2.5 py-2 text-xs text-gray-300 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                <Cog6ToothIcon className="h-4 w-4 text-gray-500" aria-hidden="true" />
                Settings
              </Link>
            </div>

            <div className="border-t border-gray-800 p-1.5">
              <button
                onClick={handleLogout}
                className="flex w-full items-center gap-2.5 rounded-onyx px-2.5 py-2 text-xs text-red-400 transition-colors hover:bg-red-500/10 hover:text-red-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
              >
                <ArrowRightOnRectangleIcon className="h-4 w-4" aria-hidden="true" />
                Sign out
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default function Header({
  onMenuClick,
  notifications = [],
  onClearNotifications,
  onDismissNotification = () => {},
  onMarkAllRead,
  onProfileClick,
  onCommandPaletteOpen,
}) {
  return (
    <header className="sticky top-0 z-30 border-b border-gray-800/80 bg-[#0b0c0d]/95">
      <div className="flex h-[60px] items-center justify-between gap-4 px-4 lg:px-6">
        <div className="flex min-w-0 items-center gap-3">
          <button
            onClick={onMenuClick}
            aria-label="Open navigation menu"
            className="rounded-onyx border border-gray-800 p-2 text-gray-400 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 lg:hidden"
          >
            <Bars3Icon className="h-[18px] w-[18px]" />
          </button>
          <div className="hidden lg:block">
            <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
              Security Workspace
            </p>
            <p className="text-[12px] text-gray-400">Evidence over noise</p>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-2.5">
          <div className="hidden md:block">
            <SearchBar onOpen={onCommandPaletteOpen} />
          </div>
          <button
            type="button"
            onClick={onCommandPaletteOpen}
            aria-label="Open search"
            className="flex h-9 w-9 items-center justify-center rounded-onyx border border-gray-800 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 md:hidden"
          >
            <MagnifyingGlassIcon className="h-4 w-4" aria-hidden="true" />
          </button>
          <NotificationsDropdown
            notifications={notifications}
            onClear={onClearNotifications}
            onDismiss={onDismissNotification}
            onMarkAllRead={onMarkAllRead}
          />
          <div className="hidden h-5 w-px bg-gray-800 sm:block" aria-hidden="true" />
          <UserMenu onProfileClick={onProfileClick} />
        </div>
      </div>
    </header>
  );
}
