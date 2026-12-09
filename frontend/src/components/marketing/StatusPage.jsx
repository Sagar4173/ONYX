/**
 * Status Page - public, read-only deployment and service health
 *
 * Reads the same public /health endpoint that operators use to confirm a
 * deployment. It shows the live commit (linked to GitHub), the service map, and
 * any warnings the backend reports. It never has access to credentials, the
 * deployment state directory, or any write operation.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowLeftIcon,
  ArrowPathIcon,
  CheckCircleIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import { OnyxLockup } from "../common";

const HEALTH_URL =
  import.meta.env.VITE_HEALTH_URL ||
  (import.meta.env.DEV ? "http://127.0.0.1:8000/health" : "/health");

const COMMIT_URL = "https://github.com/Sagar4173/ONYX/commit/";
const REFRESH_MS = 30000;

const SERVICES = [
  { key: "api", label: "API" },
  { key: "database", label: "Database" },
  { key: "scanners", label: "Scanners" },
  { key: "ai", label: "AI" },
  { key: "shared_state", label: "Shared state" },
];

const GOOD = new Set(["running", "connected", "available", "configured", "healthy", "ok"]);
const MUTED = new Set(["disabled", "inactive", "not_configured", "checking"]);

const toneFor = (value) => {
  const normalized = String(value ?? "").toLowerCase();
  if (GOOD.has(normalized)) return "good";
  if (MUTED.has(normalized)) return "muted";
  if (normalized === "" || normalized === "unknown") return "muted";
  return "bad";
};

const TONE_CLASSES = {
  good: "border-green-700/50 bg-green-900/20 text-green-400",
  muted: "border-gray-700/60 bg-gray-800/40 text-gray-400",
  bad: "border-red-800/60 bg-red-950/30 text-red-300",
  warn: "border-yellow-700/50 bg-yellow-900/20 text-yellow-300",
};

const Badge = ({ value, label }) => {
  const tone = toneFor(value);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.08em] ${TONE_CLASSES[tone]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {label || value || "unknown"}
    </span>
  );
};

const shortCommit = (commit) =>
  typeof commit === "string" && /^[0-9a-f]{7,40}$/i.test(commit) ? commit.slice(0, 7) : "unknown";

const isCommit = (commit) => typeof commit === "string" && /^[0-9a-f]{40}$/i.test(commit);

const formatTime = (value) => {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
};

const StatusPage = () => {
  const navigate = useNavigate();
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [checkedAt, setCheckedAt] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(HEALTH_URL, {
        headers: { Accept: "application/json" },
      });
      if (!response.ok) {
        throw new Error(`Health endpoint returned ${response.status}`);
      }
      const payload = await response.json();
      setHealth(payload);
      setError("");
      setCheckedAt(new Date().toISOString());
    } catch (err) {
      setError(
        err?.message === "Failed to fetch"
          ? "The status endpoint is unreachable from this browser."
          : err?.message || "The status endpoint is unreachable."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const run = () => {
      if (!cancelled) load();
    };

    run();
    const timer = setInterval(run, REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [load]);

  const status = health?.status || (error ? "unknown" : "checking");
  const statusTone =
    status === "healthy" ? "good" : status === "degraded" ? "warn" : error ? "bad" : "muted";
  const commit = health?.commit;
  const warnings = Array.isArray(health?.warnings) ? health.warnings : [];
  const issues = Array.isArray(health?.issues) ? health.issues : [];

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <header className="fixed inset-x-0 top-0 z-50 border-b border-gray-800/70 bg-gray-950/95">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <Link to="/" className="group flex items-center gap-4 text-white">
            <OnyxLockup size={40} tagline={false} />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Status
            </span>
          </Link>
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="flex items-center gap-2 text-gray-400 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          >
            <ArrowLeftIcon className="h-4 w-4" />
            <span>Back</span>
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 pb-20 pt-28">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
        >
          <div className="mb-4 inline-flex items-center gap-2 rounded-onyx border border-brass-500/20 bg-brass-500/10 px-3 py-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-brass-300" aria-hidden="true" />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
              Platform status
            </span>
          </div>
          <h1 className="font-display text-3xl leading-[1.05] tracking-tight md:text-4xl">
            System status
          </h1>
          <p className="mt-4 max-w-2xl text-sm leading-relaxed text-gray-400">
            The live commit, service map, and warnings reported by the running backend. This page
            reads the public health endpoint only and refreshes itself every 30 seconds.
          </p>

          <section
            aria-live="polite"
            className="mt-8 flex flex-col gap-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-4">
              <div
                className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-onyx border ${TONE_CLASSES[statusTone]}`}
              >
                {statusTone === "good" ? (
                  <CheckCircleIcon className="h-5 w-5" />
                ) : (
                  <ExclamationTriangleIcon className="h-5 w-5" />
                )}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-3">
                  <h2 className="font-display text-2xl leading-none tracking-tight">
                    {status === "checking" ? "Checking" : status}
                  </h2>
                  <Badge value={status} label={status} />
                </div>
                <p className="mt-2 font-mono text-[11px] text-gray-500">
                  last checked {formatTime(checkedAt)}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={load}
              disabled={loading}
              className="inline-flex items-center justify-center gap-2 rounded-onyx border border-gray-700 px-4 py-2.5 text-[13px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <ArrowPathIcon className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </section>

          {error && (
            <div
              role="alert"
              className="mt-4 rounded-onyx border border-red-900/60 bg-red-950/20 px-4 py-3 text-[12px] text-red-300"
            >
              {error}
            </div>
          )}

          <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <section className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
              <h2 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Live build
              </h2>
              <dl className="mt-5 space-y-4">
                <div>
                  <dt className="text-[10px] uppercase tracking-[0.08em] text-gray-500">Commit</dt>
                  <dd className="mt-1">
                    {isCommit(commit) ? (
                      <a
                        href={`${COMMIT_URL}${commit}`}
                        target="_blank"
                        rel="noreferrer"
                        className="font-mono text-[13px] text-brass-300 underline-offset-2 hover:text-brass-200 hover:underline"
                      >
                        {shortCommit(commit)} <span className="text-gray-600">↗</span>
                      </a>
                    ) : (
                      <span className="font-mono text-[13px] text-gray-400">unknown</span>
                    )}
                    {isCommit(commit) && (
                      <p className="mt-1 break-all font-mono text-[10px] text-gray-600">{commit}</p>
                    )}
                  </dd>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <dt className="text-[10px] uppercase tracking-[0.08em] text-gray-500">
                      Version
                    </dt>
                    <dd className="mt-1 font-mono text-[13px] text-gray-300">
                      {health?.version || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase tracking-[0.08em] text-gray-500">
                      Environment
                    </dt>
                    <dd className="mt-1 font-mono text-[13px] text-gray-300">
                      {health?.environment || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase tracking-[0.08em] text-gray-500">
                      Build date
                    </dt>
                    <dd className="mt-1 font-mono text-[13px] text-gray-300">
                      {health?.build_date || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase tracking-[0.08em] text-gray-500">
                      Observed at
                    </dt>
                    <dd className="mt-1 font-mono text-[13px] text-gray-300">
                      {formatTime(health?.timestamp)}
                    </dd>
                  </div>
                </div>
              </dl>
            </section>

            <section className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
              <h2 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Services
              </h2>
              <ul className="mt-5 divide-y divide-gray-800/70">
                {SERVICES.map(({ key, label }) => {
                  const value = health?.services?.[key];
                  return (
                    <li
                      key={key}
                      className="flex items-center justify-between gap-4 py-3 first:pt-0"
                    >
                      <span className="text-[13px] text-gray-300">{label}</span>
                      <Badge value={value} />
                    </li>
                  );
                })}
              </ul>
              {health?.database?.latency_ms != null && (
                <p className="mt-4 font-mono text-[11px] text-gray-600">
                  database latency {Math.round(health.database.latency_ms)} ms
                </p>
              )}
            </section>
          </div>

          <section className="mt-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
            <h2 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Warnings and issues
            </h2>
            {warnings.length === 0 && issues.length === 0 ? (
              <p className="mt-4 text-[13px] text-gray-400">No warnings reported.</p>
            ) : (
              <ul className="mt-4 space-y-2">
                {[...issues, ...warnings].map((item, index) => (
                  <li
                    key={`${index}-${String(item)}`}
                    className="flex items-start gap-2 text-[12px] leading-relaxed text-yellow-200/90"
                  >
                    <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-yellow-500" />
                    <span>{String(item)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <p className="mt-8 text-[12px] leading-relaxed text-gray-600">
            This page is read-only. It shows the same public data as{" "}
            <code className="font-mono text-gray-500">/health</code>; credentials, deployment state,
            and database contents are never exposed.
          </p>
        </motion.div>
      </main>
    </div>
  );
};

export default StatusPage;
