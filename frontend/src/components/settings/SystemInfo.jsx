import { motion } from "framer-motion";
import { useState, useEffect } from "react";

const statusDot = {
  connected: "bg-green-400",
  disconnected: "bg-red-400",
  error: "bg-red-400",
  checking: "bg-brass-400",
  offline: "bg-gray-500",
};

const statusLabel = {
  connected: "Connected",
  disconnected: "Disconnected",
  error: "Error",
  checking: "Checking...",
  offline: "Offline",
};

const rowVariants = {
  hidden: { opacity: 0, x: -10 },
  visible: { opacity: 1, x: 0 },
};

const CANONICAL_SCANNER_TOTAL = 14;

const SystemInfo = () => {
  const [systemInfo, setSystemInfo] = useState({
    version: "Loading...",
    build: "Loading...",
    environment: "Loading...",
    database: { status: "checking", message: "Checking..." },
    scanners: { active: 0, total: 0 },
  });

  useEffect(() => {
    let cancelled = false;
    const fetchSystemInfo = async () => {
      try {
        const API_URL = import.meta.env.DEV ? "http://127.0.0.1:8000" : "";
        const healthResponse = await fetch(`${API_URL}/health`);

        if (healthResponse.ok) {
          const healthData = await healthResponse.json();
          if (!cancelled) {
            setSystemInfo({
              version: healthData.version || "1.0.0",
              build: healthData.build_date || new Date().toISOString().split("T")[0],
              environment:
                healthData.environment || (import.meta.env.DEV ? "development" : "production"),
              database: {
                status: healthData.database?.connected ? "connected" : "disconnected",
                message: healthData.database?.connected ? "Connected" : "Disconnected",
              },
              scanners: {
                active: healthData.scanners?.active ?? 0,
                total: healthData.scanners?.total ?? CANONICAL_SCANNER_TOTAL,
              },
            });
          }
        } else if (!cancelled) {
          setSystemInfo((p) => ({
            ...p,
            database: { status: "error", message: "Error checking" },
          }));
        }
      } catch {
        if (!cancelled) {
          setSystemInfo((p) => ({
            ...p,
            version: "1.0.0",
            build: new Date().toISOString().split("T")[0],
            environment: import.meta.env.DEV ? "development" : "production",
            database: { status: "offline", message: "Offline" },
            scanners: { active: 0, total: CANONICAL_SCANNER_TOTAL },
          }));
        }
      }
    };

    fetchSystemInfo();
    const interval = setInterval(fetchSystemInfo, 30000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const dbDot = statusDot[systemInfo.database.status] || statusDot.offline;
  const dbLabel = statusLabel[systemInfo.database.status] || "Unknown";

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.05 } },
      }}
      className="mt-4 space-y-2.5"
    >
      <motion.div variants={rowVariants} className="flex items-center justify-between gap-4">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          Version
        </span>
        <span className="font-mono text-xs text-gray-200">{systemInfo.version}</span>
      </motion.div>
      <motion.div variants={rowVariants} className="flex items-center justify-between gap-4">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          Build
        </span>
        <span className="font-mono text-xs text-gray-200">{systemInfo.build}</span>
      </motion.div>
      <motion.div variants={rowVariants} className="flex items-center justify-between gap-4">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          Environment
        </span>
        <span className="text-xs text-gray-200">{systemInfo.environment}</span>
      </motion.div>
      <motion.div variants={rowVariants} className="flex items-center justify-between gap-4">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          Database
        </span>
        <span className="flex items-center gap-2">
          <span className={`inline-block h-1.5 w-1.5 rounded-full ${dbDot}`} />
          <span className="text-xs text-gray-300">{dbLabel}</span>
        </span>
      </motion.div>
      <motion.div variants={rowVariants} className="flex items-center justify-between gap-4">
        <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
          Scanners
        </span>
        <span className="flex items-center gap-2">
          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-gray-800">
            <div
              className="h-full rounded-full bg-green-400 transition-all"
              style={{
                width: `${
                  systemInfo.scanners.total > 0
                    ? (systemInfo.scanners.active / systemInfo.scanners.total) * 100
                    : 0
                }%`,
              }}
            />
          </div>
          <span
            className={`font-mono text-xs ${
              systemInfo.scanners.active > 0 ? "text-green-400" : "text-brass-300"
            }`}
          >
            {systemInfo.scanners.active}/{systemInfo.scanners.total}
          </span>
        </span>
      </motion.div>
    </motion.div>
  );
};

export default SystemInfo;
