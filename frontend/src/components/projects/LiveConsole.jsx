import { useEffect, useId, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronDownIcon, CodeBracketIcon } from "@heroicons/react/24/outline";

const LEVEL_COLORS = {
  INFO: "text-brass-300",
  WARN: "text-amber-300",
  ERROR: "text-red-300",
  DEBUG: "text-gray-600",
  SCAN: "text-green-400",
};

const ISSUE_LEVELS = new Set(["WARN", "ERROR"]);

const LiveConsole = ({
  logLines = [],
  liveScanData,
  isExpanded: controlledExpanded,
  onToggle: controlledToggle,
  embedded = false,
}) => {
  const lines = logLines.length > 0 ? logLines : (liveScanData?.scanLog ?? []);
  const [localExpanded, setLocalExpanded] = useState(false);
  const [filter, setFilter] = useState("all");
  const [copyState, setCopyState] = useState("idle");
  const consoleRef = useRef(null);
  const wasScanActiveRef = useRef(false);
  const copyTimerRef = useRef(null);
  const consoleId = useId();

  const isExpanded = controlledExpanded ?? localExpanded;
  const onToggle = controlledToggle ?? (() => setLocalExpanded((v) => !v));
  const isScanActive = Boolean(liveScanData?.isScanActive);
  const isLive = liveScanData?.connectionState === "connected";

  // Auto-expand once when a scan becomes active. Manual collapse during an
  // active scan must stick instead of being undone on every render.
  useEffect(() => {
    if (isScanActive && !wasScanActiveRef.current && controlledExpanded === undefined) {
      setLocalExpanded(true);
    }
    wasScanActiveRef.current = isScanActive;
  }, [isScanActive, controlledExpanded]);

  useEffect(
    () => () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    },
    []
  );

  const formatTime = (timestamp) => {
    const date = new Date(timestamp);
    return Number.isNaN(date.getTime()) ? timestamp : date.toLocaleTimeString();
  };

  const levelOf = (line) => String(line?.level || "INFO").toUpperCase();
  const issueCount = lines.filter((line) => ISSUE_LEVELS.has(levelOf(line))).length;
  const visibleLines =
    filter === "issues" ? lines.filter((line) => ISSUE_LEVELS.has(levelOf(line))) : lines;

  // Keep the terminal pinned to its own newest line without scrolling the page.
  useEffect(() => {
    if (isExpanded && consoleRef.current) {
      consoleRef.current.scrollTop = consoleRef.current.scrollHeight;
    }
  }, [visibleLines.length, isExpanded, filter]);

  const handleCopy = async () => {
    if (visibleLines.length === 0) return;
    const text = visibleLines
      .map((line) => `[${formatTime(line.timestamp)}] [${levelOf(line)}] ${line.message ?? ""}`)
      .join("\n");
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error("Clipboard unavailable");
      }
      await navigator.clipboard.writeText(text);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
    if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    copyTimerRef.current = setTimeout(() => setCopyState("idle"), 1800);
  };

  return (
    <div
      className={
        embedded ? "" : "mb-6 overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]"
      }
    >
      <button
        type="button"
        onClick={onToggle}
        className={`flex w-full items-center justify-between py-3 transition-colors hover:bg-white/[0.015] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
          embedded ? "border-t border-gray-800/80 px-5" : "px-4"
        }`}
        aria-expanded={isExpanded}
        aria-controls={consoleId}
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <CodeBracketIcon className="h-4 w-4 text-brass-400" />
          <span className="text-sm text-white">Scan Console</span>
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            {lines.length} lines
          </span>
          {isScanActive && (
            <span
              title={
                isLive
                  ? "Real-time updates connected"
                  : "Live stream unavailable — polling scan status every 2 seconds"
              }
              className={`flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider ${
                isLive
                  ? "border-green-500/25 bg-green-500/[0.06] text-green-300"
                  : "border-brass-500/25 bg-brass-500/[0.06] text-brass-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  isLive ? "bg-green-400" : "animate-pulse bg-brass-400"
                }`}
              />
              {isLive ? "Live" : "Polling"}
            </span>
          )}
        </div>
        <motion.div animate={{ rotate: isExpanded ? 180 : 0 }} transition={{ duration: 0.2 }}>
          <ChevronDownIcon className="h-4 w-4 text-gray-500" />
        </motion.div>
      </button>

      <AnimatePresence>
        {isExpanded && (
          <motion.div
            initial={{ height: 0 }}
            animate={{ height: "auto" }}
            exit={{ height: 0 }}
            className="overflow-hidden"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-800/80 bg-[#08090a] px-4 py-2">
              <div className="flex items-center gap-1.5" role="group" aria-label="Log level filter">
                <button
                  type="button"
                  onClick={() => setFilter("all")}
                  aria-pressed={filter === "all"}
                  className={`rounded-onyx border px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                    filter === "all"
                      ? "border-brass-500/30 bg-brass-500/[0.08] text-brass-300"
                      : "border-gray-800 text-gray-500 hover:text-gray-300"
                  }`}
                >
                  All ({lines.length})
                </button>
                <button
                  type="button"
                  onClick={() => setFilter("issues")}
                  aria-pressed={filter === "issues"}
                  className={`rounded-onyx border px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                    filter === "issues"
                      ? "border-brass-500/30 bg-brass-500/[0.08] text-brass-300"
                      : "border-gray-800 text-gray-500 hover:text-gray-300"
                  }`}
                >
                  Issues ({issueCount})
                </button>
              </div>
              <div className="flex items-center gap-3">
                {isScanActive && !isLive && (
                  <span className="hidden font-mono text-[10px] text-gray-500 sm:inline">
                    Stream offline · polling continues
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleCopy}
                  disabled={visibleLines.length === 0}
                  aria-live="polite"
                  className="rounded-onyx border border-gray-800 px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-gray-400 transition-colors hover:border-gray-700 hover:text-gray-200 disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                >
                  {copyState === "copied"
                    ? "Copied"
                    : copyState === "failed"
                      ? "Copy failed"
                      : "Copy"}
                </button>
              </div>
            </div>
            <pre
              id={consoleId}
              ref={consoleRef}
              className="custom-scrollbar max-h-72 overflow-auto border-t border-gray-800/80 bg-[#08090a] p-4 font-mono text-[11px] leading-6"
            >
              <code>
                {visibleLines.length === 0 ? (
                  <span className="text-gray-600">
                    {lines.length === 0
                      ? "Waiting for scan output..."
                      : "No warning or error lines yet."}
                  </span>
                ) : (
                  visibleLines.map((line, i) => {
                    const level = levelOf(line);
                    return (
                      <div key={i} className="break-all whitespace-pre-wrap">
                        <span className="text-gray-700">[{formatTime(line.timestamp)}] </span>
                        <span className={LEVEL_COLORS[level] || "text-gray-300"}>[{level}]</span>
                        <span className="text-gray-400"> {line.message}</span>
                      </div>
                    );
                  })
                )}
                {visibleLines.length > 0 && (
                  <span className="ml-1 inline-block h-3.5 w-1.5 translate-y-0.5 bg-brass-400/80" />
                )}
              </code>
            </pre>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default LiveConsole;
