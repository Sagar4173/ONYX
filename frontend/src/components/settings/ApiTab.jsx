import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  CheckCircleIcon,
  ClipboardIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";
import SettingCard from "./SettingCard";
import JiraCard from "./JiraCard";
import GitHubCard from "./GitHubCard";

const stagger = { hidden: {}, show: { transition: { staggerChildren: 0.05 } } };
const item = { hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0 } };

const apiBase = import.meta.env.DEV ? "http://127.0.0.1:8000" : "";

const authHeaders = () => {
  const token = localStorage.getItem("access_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
};

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-white placeholder-gray-600 focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30";

const COPY_BUTTON_CLASS =
  "rounded-onyx border border-gray-800 bg-[#0b0c0d] p-2 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40";

const ApiTab = ({ user }) => {
  const isAdmin = user?.role === "admin";

  const [webhook, setWebhook] = useState(null);
  const [loadingStatus, setLoadingStatus] = useState(false);
  const [rotating, setRotating] = useState(false);
  const [rotatedSecret, setRotatedSecret] = useState(null);

  const loadWebhookStatus = async () => {
    setLoadingStatus(true);
    try {
      const response = await fetch(`${apiBase}/api/admin/webhook/status`, {
        headers: authHeaders(),
      });
      if (response.ok) {
        setWebhook(await response.json());
      }
    } catch (error) {
      // status is informational only
    } finally {
      setLoadingStatus(false);
    }
  };

  useEffect(() => {
    if (isAdmin) {
      loadWebhookStatus();
    }
  }, [isAdmin]);

  const handleCopy = (text, label) => {
    navigator.clipboard.writeText(text);
    toast.success(`${label} copied to clipboard`);
  };

  const handleRotate = async () => {
    if (
      !window.confirm(
        "Rotating the webhook secret invalidates the current one immediately after restart. " +
          "Any GitHub webhook still using the old secret will start receiving 401 responses. Continue?"
      )
    ) {
      return;
    }

    setRotating(true);
    try {
      const response = await fetch(`${apiBase}/api/admin/webhook/rotate`, {
        method: "POST",
        headers: authHeaders(),
      });
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail || "Failed to rotate webhook secret");
      }
      setRotatedSecret(body.secret);
      toast.success("Webhook secret rotated!");
      loadWebhookStatus();
    } catch (error) {
      toast.error(error.message || "Failed to rotate webhook secret");
    } finally {
      setRotating(false);
    }
  };

  return (
    <motion.div className="space-y-5" variants={stagger} initial="hidden" animate="show">
      <h2 className="font-display text-lg tracking-wide text-white">API &amp; Integration</h2>

      <motion.div variants={item}>
        <SettingCard
          title="Webhook Integration"
          description="Send repository events from GitHub to ONYX for automated security scans"
        >
          <div className="w-full max-w-lg space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                Status
              </span>
              {loadingStatus ? (
                <span className="text-sm text-gray-500">Loading...</span>
              ) : webhook?.configured ? (
                <span className="inline-flex items-center gap-1.5 text-sm text-green-400">
                  <CheckCircleIcon className="h-4 w-4" /> Configured
                  <span className="font-mono text-xs text-gray-500">
                    (prefix {webhook.secret_prefix}...)
                  </span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-sm text-brass-300">
                  <ExclamationTriangleIcon className="h-4 w-4" /> Not configured
                </span>
              )}
            </div>

            {isAdmin && webhook && (
              <>
                <div>
                  <label className="mb-1 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
                    Webhook URL
                  </label>
                  <div className="flex items-center gap-2">
                    <input type="text" readOnly value={webhook.url} className={INPUT_CLASS} />
                    <button
                      onClick={() => handleCopy(webhook.url, "Webhook URL")}
                      className={COPY_BUTTON_CLASS}
                      title="Copy webhook URL"
                    >
                      <ClipboardIcon className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <button
                    onClick={handleRotate}
                    disabled={rotating}
                    className="inline-flex items-center justify-center rounded-onyx border border-red-500/30 bg-red-500/[0.07] px-3 py-1.5 text-xs font-medium text-red-300 transition-colors hover:bg-red-500/[0.12] disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500/40"
                  >
                    {rotating ? "Rotating..." : "Rotate Secret"}
                  </button>
                  {webhook.configured && (
                    <span className="font-mono text-xs text-gray-500">
                      Header: <code className="text-gray-400">x-onyx-webhook-secret</code>
                    </span>
                  )}
                </div>
              </>
            )}

            {rotatedSecret && (
              <div className="space-y-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.06] p-3">
                <p className="text-xs leading-relaxed text-brass-200">
                  New secret (shown once): copy it now. The old secret stops working immediately.
                  Update your GitHub webhook, then restart the backend service (
                  <code className="font-mono">systemctl restart onyx-backend</code>) to apply it.
                </p>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    readOnly
                    value={rotatedSecret}
                    className={`${INPUT_CLASS} font-mono`}
                  />
                  <button
                    onClick={() => handleCopy(rotatedSecret, "Secret")}
                    className={COPY_BUTTON_CLASS}
                    title="Copy new secret"
                  >
                    <ClipboardIcon className="h-4 w-4" />
                  </button>
                </div>
              </div>
            )}

            {!isAdmin && (
              <p className="text-xs text-gray-500">
                Webhook configuration is available to administrators.
              </p>
            )}
          </div>
        </SettingCard>
      </motion.div>

      <motion.div variants={item}>
        <JiraCard />
      </motion.div>

      <motion.div variants={item}>
        <GitHubCard />
      </motion.div>

      <motion.div variants={item}>
        <SettingCard title="Rate Limiting" description="API request limits per hour">
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="number"
              value={1000}
              readOnly
              className="w-24 rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-white focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30"
            />
            <span className="text-gray-400">requests/hour (platform default)</span>
          </div>
        </SettingCard>
      </motion.div>
    </motion.div>
  );
};

export default ApiTab;
