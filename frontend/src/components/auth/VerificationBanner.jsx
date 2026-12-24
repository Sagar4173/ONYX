/**
 * Email Verification Banner
 * Shows a persistent banner for unverified users prompting them to verify their email
 */
import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  ExclamationTriangleIcon,
  EnvelopeIcon,
  XMarkIcon,
  ArrowPathIcon,
} from "@heroicons/react/24/outline";
import { CheckCircleIcon } from "@heroicons/react/24/solid";
import toast from "react-hot-toast";
import { useAuth } from "./AuthContext";

export const VerificationBanner = () => {
  const { user, resendVerificationEmail } = useAuth();
  const [isResending, setIsResending] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [emailSent, setEmailSent] = useState(false);

  // Don't show if user is verified
  if (!user || user.is_email_verified) {
    return null;
  }

  const handleResendEmail = async () => {
    if (isResending) return;

    setIsResending(true);
    try {
      const response = await resendVerificationEmail(user.email);
      setEmailSent(true);
      toast.success(response?.message || "Verification email sent! Check your inbox.");
    } catch (error) {
      toast.error(
        error?.response?.data?.detail || "Failed to send verification email. Please try again."
      );
    } finally {
      setIsResending(false);
    }
  };

  return (
    <AnimatePresence>
      {!dismissed && (
        <motion.div
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.3 }}
          className="overflow-hidden"
        >
          <div className="border-b border-brass-500/25 bg-brass-500/[0.06]">
            <div className="mx-auto max-w-7xl px-4 py-3">
              <div className="flex items-center justify-between gap-4">
                <div className="flex min-w-0 flex-1 items-center gap-3">
                  <div className="flex-shrink-0 rounded-onyx border border-brass-500/25 bg-brass-500/10 p-2">
                    <ExclamationTriangleIcon className="h-5 w-5 text-brass-300" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                      Email not verified
                    </p>
                    <p className="truncate text-xs text-gray-400">
                      Verify your email (<span className="text-gray-300">{user.email}</span>) to
                      access all features
                    </p>
                  </div>
                </div>

                <div className="flex flex-shrink-0 items-center gap-2">
                  {emailSent ? (
                    <div className="flex items-center gap-2 text-sm text-green-300">
                      <CheckCircleIcon className="h-4 w-4" />
                      <span>Email sent!</span>
                    </div>
                  ) : (
                    <button
                      onClick={handleResendEmail}
                      disabled={isResending}
                      className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-3 py-1.5 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {isResending ? (
                        <ArrowPathIcon className="h-4 w-4 animate-spin" />
                      ) : (
                        <EnvelopeIcon className="h-4 w-4" />
                      )}
                      {isResending ? "Sending..." : "Resend Email"}
                    </button>
                  )}

                  <button
                    onClick={() => setDismissed(true)}
                    className="rounded-onyx p-1.5 text-gray-500 transition-colors hover:bg-white/[0.03] hover:text-white"
                    title="Dismiss for now"
                  >
                    <XMarkIcon className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};

export default VerificationBanner;
