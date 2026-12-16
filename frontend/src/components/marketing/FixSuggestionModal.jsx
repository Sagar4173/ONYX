import { motion, AnimatePresence } from "framer-motion";
import { ExclamationTriangleIcon, LockClosedIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { useNavigate } from "react-router-dom";
import { fixSuggestions } from "./landingPageData";

const FixSuggestionModal = ({ type, onClose }) => {
  const navigate = useNavigate();
  const suggestion = fixSuggestions[type];
  const isSql = type === "sql";

  return (
    <AnimatePresence>
      {suggestion && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-4 backdrop-blur-none"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.99, y: 6 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.99, y: 4 }}
            transition={{ duration: 0.15, ease: "easeOut" }}
            role="dialog"
            aria-modal="true"
            aria-label={suggestion.title}
            className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-panel border border-gray-800 bg-[#0e1011] shadow-raised"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="border-b border-gray-800/80 p-6">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3">
                  <div
                    className={`flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-onyx border ${
                      isSql
                        ? "border-red-900/60 bg-red-950/30"
                        : "border-amber-900/60 bg-amber-950/30"
                    }`}
                  >
                    {isSql ? (
                      <ExclamationTriangleIcon className="h-4 w-4 text-red-400" />
                    ) : (
                      <LockClosedIcon className="h-4 w-4 text-amber-400" />
                    )}
                  </div>
                  <div>
                    <p className="eyebrow mb-2 text-gray-500">Example finding</p>
                    <h3 className="font-display text-2xl leading-tight tracking-tight text-white">
                      {suggestion.title}
                    </h3>
                    <span
                      className={`mt-2 inline-block rounded-full border px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.12em] ${
                        isSql
                          ? "border-red-900/60 text-red-300"
                          : "border-amber-900/60 text-amber-300"
                      }`}
                    >
                      {suggestion.severity}
                    </span>
                  </div>
                </div>
                <button
                  onClick={onClose}
                  aria-label="Close dialog"
                  className="rounded-sm p-1.5 text-gray-500 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  <XMarkIcon className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="space-y-6 p-6">
              <div>
                <h4 className="mb-2 font-mono text-[9px] uppercase tracking-[0.14em] text-gray-500">
                  Problem
                </h4>
                <p className="text-sm leading-relaxed text-gray-300">{suggestion.problem}</p>
              </div>
              <div>
                <h4 className="mb-2 font-mono text-[9px] uppercase tracking-[0.14em] text-gray-500">
                  Remediation
                </h4>
                <pre className="overflow-x-auto rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4">
                  <code className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-gray-300">
                    {suggestion.fix}
                  </code>
                </pre>
              </div>
              <div>
                <h4 className="mb-2 font-mono text-[9px] uppercase tracking-[0.14em] text-gray-500">
                  Why it matters
                </h4>
                <p className="text-sm leading-relaxed text-gray-400">{suggestion.explanation}</p>
              </div>
            </div>

            <div className="flex justify-end gap-3 border-t border-gray-800/80 p-6">
              <button
                onClick={onClose}
                className="rounded-onyx border border-gray-700 px-4 py-2 text-[13px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white"
              >
                Close
              </button>
              <button
                onClick={() => {
                  navigate("/register");
                  onClose();
                }}
                className="rounded-onyx bg-brass-500 px-4 py-2 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400"
              >
                Create account
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export default FixSuggestionModal;
