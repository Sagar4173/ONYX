import { useState, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  CheckCircleIcon,
  ExclamationTriangleIcon,
  ArrowPathIcon,
  EnvelopeIcon,
} from "@heroicons/react/24/outline";
import toast from "react-hot-toast";

import { authAPI } from "../../services/api";

const panelClass =
  "mx-auto w-full max-w-md rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 sm:p-8";

/**
 * EmailVerification — handles the post-registration verification link.
 * Flat obsidian panel; loading, success, already-verified, and error states.
 */
export const EmailVerification = ({ token, onVerified, onSuccess, onError }) => {
  const [isVerifying, setIsVerifying] = useState(false);
  const [verificationStatus, setVerificationStatus] = useState(null);
  const [errorMessage, setErrorMessage] = useState(
    token ? "" : "This verification link is missing its token. Request a new link below."
  );
  const [email, setEmail] = useState("");
  const [isResending, setIsResending] = useState(false);
  const [resendSuccess, setResendSuccess] = useState(false);
  const [alreadyVerified, setAlreadyVerified] = useState(false);

  const handleVerifyEmail = useCallback(
    async (verificationToken) => {
      setIsVerifying(true);
      try {
        await authAPI.verifyEmail(verificationToken);
        setVerificationStatus("success");
        onVerified && onVerified();
      } catch (error) {
        const errorMsg =
          error.response?.data?.detail ||
          error.response?.data?.message ||
          error.message ||
          "Email verification failed";

        if (errorMsg.toLowerCase().includes("already verified")) {
          setVerificationStatus("success");
          onVerified && onVerified();
        } else {
          setVerificationStatus("error");
          setErrorMessage(errorMsg);
          console.error("Email verification error:", errorMsg);
        }
      } finally {
        setIsVerifying(false);
      }
    },
    [onVerified]
  );

  useEffect(() => {
    if (token) {
      handleVerifyEmail(token);
    }
  }, [token, handleVerifyEmail]);

  const resendVerification = async () => {
    if (!email || !email.includes("@")) {
      toast.error("Please enter a valid email address");
      return;
    }

    setIsResending(true);
    setAlreadyVerified(false);
    try {
      const response = await authAPI.resendVerificationEmail(email);
      if (response.message?.toLowerCase().includes("already verified")) {
        setAlreadyVerified(true);
        toast.success("Your email is already verified. You can sign in now.");
      } else {
        setResendSuccess(true);
        toast.success("Verification email sent. Check your inbox.");
      }
    } catch (error) {
      const errorMsg = error.response?.data?.detail || "Failed to resend verification email";
      toast.error(errorMsg);
    } finally {
      setIsResending(false);
    }
  };

  const iconShell = "mb-5 inline-flex h-11 w-11 items-center justify-center rounded-onyx border";

  const loadingView = (
    <motion.div
      key="verifying"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.2 }}
      className={panelClass}
    >
      <div className={`${iconShell} border-brass-500/25 bg-brass-500/10`}>
        <ArrowPathIcon className="h-5 w-5 animate-spin text-brass-300" />
      </div>
      <p className="eyebrow mb-3 text-brass-400/80">Verification</p>
      <h2 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
        Verifying your email
      </h2>
      <p className="mt-3 text-xs leading-relaxed text-gray-500">
        This takes a moment. Keep this tab open while the link is checked.
      </p>
    </motion.div>
  );

  const successView = (
    <motion.div
      key="success"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.2 }}
      className={panelClass}
    >
      <div className={`${iconShell} border-brass-500/25 bg-brass-500/10`}>
        <CheckCircleIcon className="h-5 w-5 text-brass-300" />
      </div>
      <p className="eyebrow mb-3 text-brass-400/80">Verified</p>
      <h2 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
        Email confirmed
      </h2>
      <p className="mt-3 text-xs leading-relaxed text-gray-500">
        Your account is active. Sign in to open your workspace and start the guided setup.
      </p>
      <button
        onClick={onSuccess}
        className="mt-7 w-full rounded-onyx bg-brass-500 px-4 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
      >
        Continue to sign in
      </button>
    </motion.div>
  );

  const alreadyVerifiedView = (
    <motion.div
      key="already-verified"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.2 }}
      className={panelClass}
    >
      <div className={`${iconShell} border-brass-500/25 bg-brass-500/10`}>
        <CheckCircleIcon className="h-5 w-5 text-brass-300" />
      </div>
      <p className="eyebrow mb-3 text-brass-400/80">Already verified</p>
      <h2 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
        Nothing left to confirm
      </h2>
      <p className="mt-3 text-xs leading-relaxed text-gray-500">
        <span className="text-gray-300">{email}</span> is already verified. You can sign in now.
      </p>
      <button
        onClick={onError}
        className="mt-7 w-full rounded-onyx border border-gray-700 px-4 py-2.5 text-[13px] font-medium text-gray-200 transition-colors hover:border-brass-500/40 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
      >
        Go to sign in
      </button>
    </motion.div>
  );

  const errorView = (
    <motion.div
      key="error"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.2 }}
      className={panelClass}
    >
      <div className={`${iconShell} border-red-900/60 bg-red-950/30`}>
        <ExclamationTriangleIcon className="h-5 w-5 text-red-400" />
      </div>
      <p className="eyebrow mb-3 text-red-400/80">Verification failed</p>
      <h2 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
        That link didn't work
      </h2>
      <p className="mt-3 text-xs leading-relaxed text-gray-500">
        {errorMessage || "The verification link is invalid or has expired."}
      </p>

      {resendSuccess ? (
        <div className="mt-6 rounded-onyx border border-emerald-900/60 bg-emerald-950/20 p-4">
          <div className="mb-1.5 flex items-center gap-2">
            <CheckCircleIcon className="h-4 w-4 text-emerald-400" />
            <span className="text-xs font-medium text-emerald-300">Email sent</span>
          </div>
          <p className="text-xs leading-relaxed text-gray-400">
            A new verification link is on its way to <span className="text-gray-200">{email}</span>.
            Check your inbox and spam folder.
          </p>
        </div>
      ) : (
        <div className="mt-6">
          <label className="mb-2 flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.08em] text-gray-400">
            <EnvelopeIcon className="h-3.5 w-3.5 text-brass-400" />
            Email address
          </label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@company.com"
            className="w-full rounded-onyx border border-gray-700 bg-gray-900/60 px-3.5 py-2.5 text-sm text-gray-100 placeholder-gray-600 transition-colors focus:border-brass-500/60 focus:outline-none focus:ring-1 focus:ring-brass-500/30"
            onKeyDown={(e) => e.key === "Enter" && resendVerification()}
          />
          <button
            onClick={resendVerification}
            disabled={isResending || !email}
            className="mt-3 flex w-full items-center justify-center gap-2 rounded-onyx bg-brass-500 px-4 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 disabled:cursor-not-allowed disabled:bg-gray-800 disabled:text-gray-600"
          >
            {isResending ? (
              <>
                <ArrowPathIcon className="h-4 w-4 animate-spin" />
                Sending…
              </>
            ) : (
              "Resend verification email"
            )}
          </button>
        </div>
      )}

      <button
        onClick={onError}
        className="mt-4 w-full rounded-sm py-1 text-xs text-gray-500 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
      >
        Return to sign in
      </button>
    </motion.div>
  );

  return (
    <AnimatePresence mode="wait">
      {isVerifying
        ? loadingView
        : !token
          ? errorView
          : verificationStatus === "success"
            ? successView
            : alreadyVerified
              ? alreadyVerifiedView
              : verificationStatus === "error"
                ? errorView
                : null}
    </AnimatePresence>
  );
};

export default EmailVerification;
