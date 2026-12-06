import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import {
  BellIcon,
  EnvelopeIcon,
  DevicePhoneMobileIcon,
  ShieldExclamationIcon,
  SparklesIcon,
  BoltIcon,
  CheckCircleIcon,
  XMarkIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import { HeartIcon } from "@heroicons/react/24/solid";
import toast from "react-hot-toast";
import { authAPI } from "../../services/api";

const categories = [
  {
    key: "email",
    title: "Email notifications",
    description: "Receive important updates and alerts via email",
    icon: EnvelopeIcon,
    tone: "border-brass-500/25 bg-brass-500/10 text-brass-300",
  },
  {
    key: "push",
    title: "Push notifications",
    description: "Get real-time alerts on your device",
    icon: DevicePhoneMobileIcon,
    tone: "border-gray-800 bg-[#111214] text-gray-400",
  },
  {
    key: "security",
    title: "Security alerts",
    description: "Critical security notifications and login alerts",
    icon: ShieldExclamationIcon,
    tone: "border-amber-900/40 bg-amber-950/15 text-amber-300",
    recommended: true,
  },
  {
    key: "updates",
    title: "Product updates",
    description: "New features, improvements, and platform updates",
    icon: SparklesIcon,
    tone: "border-emerald-900/40 bg-emerald-950/10 text-emerald-300",
  },
  {
    key: "marketing",
    title: "Marketing & promotions",
    description: "Special offers, tips, and educational content",
    icon: HeartIcon,
    tone: "border-gray-800 bg-[#111214] text-gray-500",
  },
];

const staggerVariants = {
  hidden: { opacity: 0, y: 8 },
  visible: (i) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.04, duration: 0.2 },
  }),
};

export const NotificationPreferences = () => {
  const [notifications, setNotifications] = useState({
    email: true,
    push: true,
    security: true,
    updates: false,
    marketing: false,
  });
  const [savingNotifications, setSavingNotifications] = useState(false);
  const [loadingNotifications, setLoadingNotifications] = useState(true);

  useEffect(() => {
    const fetchNotifications = async () => {
      try {
        setLoadingNotifications(true);
        const prefs = await authAPI.getNotificationPreferences();
        setNotifications({
          email: prefs.email ?? true,
          push: prefs.push ?? true,
          security: prefs.security ?? true,
          updates: prefs.updates ?? false,
          marketing: prefs.marketing ?? false,
        });
      } catch (error) {
        console.debug("Could not fetch notification preferences:", error);
      } finally {
        setLoadingNotifications(false);
      }
    };
    fetchNotifications();
  }, []);

  const handleToggle = async (key) => {
    const newValue = !notifications[key];
    const prevNotifications = { ...notifications };

    setNotifications((prev) => ({ ...prev, [key]: newValue }));

    try {
      setSavingNotifications(true);
      await authAPI.updateNotificationPreferences({ [key]: newValue });
    } catch (error) {
      setNotifications(prevNotifications);
      toast.error("Failed to update notification preferences");
    } finally {
      setSavingNotifications(false);
    }
  };

  const setAll = async (values) => {
    setNotifications(values);
    try {
      setSavingNotifications(true);
      await authAPI.updateNotificationPreferences(values);
      const isAllOn = Object.values(values).every(Boolean);
      toast.success(isAllOn ? "All notifications enabled" : "Only security alerts enabled");
    } catch (error) {
      toast.error("Failed to update preferences");
    } finally {
      setSavingNotifications(false);
    }
  };

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      className="space-y-4"
      variants={{ visible: { transition: { staggerChildren: 0.03 } } }}
    >
      <motion.div custom={0} variants={staggerVariants}>
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <div className="flex items-center gap-4">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/10">
              <BellIcon className="h-5 w-5 text-brass-300" aria-hidden="true" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="eyebrow text-gray-500">Delivery</p>
              <h3 className="mt-1 font-display text-xl leading-none tracking-tight text-white">
                Notification preferences
              </h3>
              <p className="mt-1.5 text-xs text-gray-500">
                {loadingNotifications
                  ? "Loading preferences..."
                  : "Control how and when you receive notifications"}
              </p>
            </div>
            {savingNotifications && (
              <ArrowPathIcon
                className="h-4 w-4 shrink-0 animate-spin text-brass-300"
                aria-label="Saving preferences"
              />
            )}
          </div>
        </div>
      </motion.div>

      <motion.div custom={1} variants={staggerVariants}>
        <div className="space-y-2">
          {loadingNotifications ? (
            <div className="space-y-2">
              {[1, 2, 3, 4, 5].map((i) => (
                <div
                  key={i}
                  className="flex animate-pulse items-center gap-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4"
                >
                  <div className="h-9 w-9 shrink-0 rounded-onyx bg-gray-800" />
                  <div className="flex-1 space-y-2">
                    <div className="h-3 w-1/4 rounded bg-gray-800" />
                    <div className="h-2.5 w-1/2 rounded bg-gray-800" />
                  </div>
                  <div className="h-6 w-11 rounded-full bg-gray-800" />
                </div>
              ))}
            </div>
          ) : (
            categories.map((item) => (
              <div
                key={item.key}
                className="flex items-center justify-between gap-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4 transition-colors hover:border-gray-700"
              >
                <div className="flex min-w-0 items-center gap-3.5">
                  <div
                    className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-onyx border ${item.tone}`}
                  >
                    <item.icon className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-[13px] font-medium text-gray-100">{item.title}</h4>
                      {item.recommended && (
                        <span className="rounded-full border border-amber-900/50 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-amber-300">
                          Recommended
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-gray-500">{item.description}</p>
                  </div>
                </div>
                <button
                  role="switch"
                  aria-checked={notifications[item.key]}
                  aria-label={`${item.title}: ${notifications[item.key] ? "enabled" : "disabled"}`}
                  onClick={() => handleToggle(item.key)}
                  disabled={savingNotifications}
                  className={`relative h-6 w-11 flex-shrink-0 rounded-full transition-colors disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] ${
                    notifications[item.key] ? "bg-brass-500" : "bg-gray-800"
                  }`}
                >
                  <span
                    className={`absolute top-0.5 h-5 w-5 rounded-full transition-all duration-200 ${
                      notifications[item.key] ? "left-[22px] bg-gray-950" : "left-0.5 bg-gray-500"
                    }`}
                    aria-hidden="true"
                  />
                </button>
              </div>
            ))
          )}
        </div>
      </motion.div>

      <motion.div custom={2} variants={staggerVariants}>
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <h4 className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.14em] text-gray-500">
            <BoltIcon className="h-3.5 w-3.5 text-brass-300" aria-hidden="true" />
            Quick actions
          </h4>
          <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button
              onClick={() =>
                setAll({ email: true, push: true, security: true, updates: true, marketing: true })
              }
              disabled={savingNotifications}
              className="flex items-center justify-center gap-2 rounded-onyx border border-brass-500/30 px-4 py-2.5 text-[12px] font-medium text-brass-300 transition-colors hover:border-brass-500/60 hover:bg-brass-500/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
            >
              <CheckCircleIcon className="h-4 w-4" aria-hidden="true" />
              Enable all
            </button>
            <button
              onClick={() =>
                setAll({
                  email: false,
                  push: false,
                  security: true,
                  updates: false,
                  marketing: false,
                })
              }
              disabled={savingNotifications}
              className="flex items-center justify-center gap-2 rounded-onyx border border-gray-700 px-4 py-2.5 text-[12px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
            >
              <XMarkIcon className="h-4 w-4" aria-hidden="true" />
              Minimal only
            </button>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
};
