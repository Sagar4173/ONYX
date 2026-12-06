import { motion } from "framer-motion";
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  EnvelopeIcon,
  ChevronRightIcon,
  ShieldCheckIcon,
  CheckBadgeIcon,
  StarIcon,
  ClockIcon,
  CalendarIcon,
} from "@heroicons/react/24/outline";

const staggerVariants = {
  hidden: { opacity: 0, y: 8 },
  visible: (i) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.04, duration: 0.2 },
  }),
};

export const AccountInfo = ({ user, handleResendVerification, formatDate, formatDateTime }) => {
  const isVerified = Boolean(user?.is_email_verified);

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      className="space-y-4"
      variants={{ visible: { transition: { staggerChildren: 0.03 } } }}
    >
      <motion.div custom={0} variants={staggerVariants}>
        <div
          className={`rounded-panel border p-5 ${
            isVerified
              ? "border-emerald-900/40 bg-emerald-950/[0.06]"
              : "border-amber-900/40 bg-amber-950/[0.06]"
          }`}
        >
          <div className="flex items-start gap-4">
            <div
              className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-onyx border ${
                isVerified
                  ? "border-emerald-900/50 bg-emerald-950/20"
                  : "border-amber-900/50 bg-amber-950/20"
              }`}
            >
              {isVerified ? (
                <CheckCircleIcon className="h-5 w-5 text-emerald-400" aria-hidden="true" />
              ) : (
                <ExclamationTriangleIcon className="h-5 w-5 text-amber-300" aria-hidden="true" />
              )}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm font-medium text-white">Email verification</h3>
                <span
                  className={`rounded-full border px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] ${
                    isVerified
                      ? "border-emerald-900/50 text-emerald-300"
                      : "border-amber-900/50 text-amber-300"
                  }`}
                >
                  {isVerified ? "Complete" : "Pending"}
                </span>
              </div>
              <p className="mt-2 max-w-xl text-xs leading-relaxed text-gray-500">
                {isVerified
                  ? "Your email address has been verified."
                  : "Verify your email to unlock all features, improve account security, and receive important notifications."}
              </p>
              {!isVerified && (
                <button
                  onClick={handleResendVerification}
                  className="mt-4 inline-flex items-center gap-2 rounded-onyx border border-amber-800/60 px-3.5 py-2 text-[12px] font-medium text-amber-300 transition-colors hover:border-amber-700 hover:text-amber-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
                >
                  <EnvelopeIcon className="h-4 w-4" aria-hidden="true" />
                  Resend verification email
                  <ChevronRightIcon className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>
        </div>
      </motion.div>

      <motion.div custom={1} variants={staggerVariants}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d]">
                <ShieldCheckIcon className="h-4 w-4 text-brass-300" aria-hidden="true" />
              </div>
              <h4 className="text-sm font-medium text-white">Account status</h4>
            </div>
            <dl className="mt-4 space-y-2">
              <div className="flex items-center justify-between rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5">
                <dt className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                  <CheckBadgeIcon className="h-3.5 w-3.5" aria-hidden="true" />
                  Status
                </dt>
                <dd>
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-900/50 px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.1em] text-emerald-300">
                    <span className="h-1 w-1 rounded-full bg-emerald-400" aria-hidden="true" />
                    {user?.status || "Active"}
                  </span>
                </dd>
              </div>
              <div className="flex items-center justify-between rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5">
                <dt className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                  <StarIcon className="h-3.5 w-3.5" aria-hidden="true" />
                  Role
                </dt>
                <dd>
                  <span className="rounded-full border border-brass-500/30 px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.1em] capitalize text-brass-300">
                    {user?.role || "User"}
                  </span>
                </dd>
              </div>
            </dl>
          </div>

          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d]">
                <ClockIcon className="h-4 w-4 text-brass-300" aria-hidden="true" />
              </div>
              <h4 className="text-sm font-medium text-white">Activity</h4>
            </div>
            <dl className="mt-4 space-y-2">
              <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5">
                <dt className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                  <CalendarIcon className="h-3.5 w-3.5" aria-hidden="true" />
                  Member since
                </dt>
                <dd className="mt-1.5 text-[13px] text-gray-200">{formatDate(user?.created_at)}</dd>
              </div>
              <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3.5 py-2.5">
                <dt className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                  <ClockIcon className="h-3.5 w-3.5" aria-hidden="true" />
                  Last login
                </dt>
                <dd className="mt-1.5 text-[13px] text-gray-200">
                  {formatDateTime(user?.last_login)}
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </motion.div>
    </motion.div>
  );
};
