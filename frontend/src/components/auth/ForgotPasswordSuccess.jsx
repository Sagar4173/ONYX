import { motion } from "framer-motion";
import { PaperAirplaneIcon, EnvelopeIcon } from "@heroicons/react/24/outline";

/**
 * ForgotPasswordSuccess — confirms a reset link request without implying the
 * account exists. Flat surface, single brass accent.
 */
export const ForgotPasswordSuccess = ({ email, onSwitchToLogin }) => {
  return (
    <motion.div
      className="p-6 sm:p-8"
      initial="hidden"
      animate="visible"
      variants={{
        hidden: {},
        visible: { transition: { staggerChildren: 0.05 } },
      }}
    >
      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-6 flex h-11 w-11 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/10"
      >
        <PaperAirplaneIcon className="h-5 w-5 text-brass-300" />
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-6"
      >
        <p className="eyebrow mb-3 text-brass-400/80">Check your inbox</p>
        <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white">
          Reset link sent
        </h2>
        <p className="mt-3 text-xs leading-relaxed text-gray-500">
          If an account exists for this address, a single-use reset link is on its way. The link
          expires in one hour.
        </p>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-6 flex items-center gap-2.5 rounded-onyx border border-gray-800 bg-gray-900/40 px-3.5 py-3"
      >
        <EnvelopeIcon className="h-4 w-4 flex-shrink-0 text-brass-400" />
        <span className="truncate text-[13px] text-gray-200">{email}</span>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-6 rounded-panel border border-gray-800/80 p-4"
      >
        <p className="mb-3 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
          Next steps
        </p>
        <ol className="space-y-2 text-xs leading-relaxed text-gray-400">
          <li className="flex gap-3">
            <span className="font-mono text-[10px] text-brass-500">01</span>
            Open the reset link from the email.
          </li>
          <li className="flex gap-3">
            <span className="font-mono text-[10px] text-brass-500">02</span>
            Choose a new password unique to ONYX.
          </li>
          <li className="flex gap-3">
            <span className="font-mono text-[10px] text-brass-500">03</span>
            Sign in with the new credentials.
          </li>
        </ol>
        <p className="mt-3 border-t border-gray-800/80 pt-3 text-[11px] text-gray-600">
          No email within a few minutes? Check spam, then request another link.
        </p>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
      >
        <button
          type="button"
          onClick={onSwitchToLogin}
          className="w-full rounded-onyx border border-gray-700 px-4 py-2.5 text-sm font-medium text-gray-200 transition-colors hover:border-brass-500/40 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          Back to sign in
        </button>
      </motion.div>
    </motion.div>
  );
};
