import { CheckIcon } from "@heroicons/react/24/outline";
import { motion, useReducedMotion } from "framer-motion";

export function VerifiedBadge({ verification, className = "" }) {
  const reduceMotion = useReducedMotion();
  const total = verification?.total_findings;
  return (
    <div
      role="status"
      className={`relative overflow-hidden rounded-onyx border border-brass-500/30 bg-brass-500/[0.05] p-4 ${className}`}
    >
      <motion.div
        className="flex items-center gap-3"
        initial={reduceMotion ? false : { opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25, ease: "easeOut" }}
      >
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-brass-500/30 bg-brass-500/10">
          <CheckIcon className="h-5 w-5 text-brass-300" />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-medium text-white">
            Verified — re-scan no longer detects this finding
          </p>
          <p className="text-xs leading-relaxed text-gray-500">
            {total != null
              ? `The fix branch was re-scanned; total findings dropped to ${total}.`
              : "The fix branch was re-scanned and the original check now passes."}
          </p>
        </div>
      </motion.div>
      {!reduceMotion && (
        <span
          aria-hidden="true"
          data-testid="verified-sweep"
          className="pointer-events-none absolute inset-y-0 left-0 w-px bg-brass-400/50"
        />
      )}
    </div>
  );
}
