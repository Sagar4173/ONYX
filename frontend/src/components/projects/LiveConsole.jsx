import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronDownIcon, CodeBracketIcon } from "@heroicons/react/24/outline";

const LEVEL_COLORS = {
  INFO: "text-brass-300",
  WARN: "text-amber-300",
  ERROR: "text-red-300",
  DEBUG: "text-gray-600",
  SCAN: "text-green-400",
};

const LiveConsole = ({
  logLines = [],
  liveScanData,
  isExpanded: controlledExpanded,
  onToggle: controlledToggle,
  embedded = false,
}) => {
  const lines = logLines.length > 0 ? logLines : (liveScanData?.scanLog ?? []);
  const [localExpanded, setLocalExpanded] = useState(false);
  const consoleRef = useRef(null);

  const isExpanded = controlledExpanded ?? localExpanded;
  const onToggle = controlledToggle ?? (() => setLocalExpanded((v) => !v));

  useEffect(() => {
    if (liveScanData?.isScanActive && !localExpanded) {
      setLocalExpanded(true);
    }
  }, [liveScanData?.isScanActive, localExpanded]);

  // Keep the terminal pinned to its own newest line without scrolling the page.
  useEffect(() => {
    if (isExpanded && consoleRef.current) {
      consoleRef.current.scrollTop = consoleRef.current.scrollHeight;
    }
  }, [lines.length, isExpanded]);

  const formatTime = (timestamp) => {
    const date = new Date(timestamp);
    return Number.isNaN(date.getTime()) ? timestamp : date.toLocaleTimeString();
  };

  return (
    <div
      className={
        embedded ? "" : "mb-6 overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]"
      }
    >
      <button
        onClick={onToggle}
        className={`flex w-full items-center justify-between py-3 transition-colors hover:bg-white/[0.015] focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
          embedded ? "border-t border-gray-800/80 px-5" : "px-4"
        }`}
        aria-expanded={isExpanded}
      >
        <div className="flex items-center gap-2.5">
          <CodeBracketIcon className="h-4 w-4 text-brass-400" />
          <span className="text-sm text-white">Scan Console</span>
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            {lines.length} lines
          </span>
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
            <pre
              ref={consoleRef}
              className="custom-scrollbar max-h-72 overflow-auto border-t border-gray-800/80 bg-[#08090a] p-4 font-mono text-[11px] leading-6"
            >
              <code>
                {lines.length === 0 ? (
                  <span className="text-gray-600">Waiting for scan output...</span>
                ) : (
                  lines.map((line, i) => (
                    <div key={i} className="break-all whitespace-pre-wrap">
                      <span className="text-gray-700">[{formatTime(line.timestamp)}] </span>
                      <span className={LEVEL_COLORS[line.level] || "text-gray-300"}>
                        [{line.level}]
                      </span>
                      <span className="text-gray-400"> {line.message}</span>
                    </div>
                  ))
                )}
                {lines.length > 0 && (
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
