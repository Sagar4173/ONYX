import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { EnvelopeIcon, CheckCircleIcon, ArrowPathIcon } from "@heroicons/react/24/outline";
import toast from "react-hot-toast";

const NEXT_STEPS = [
  { label: "Verify your email", description: "Open the link in your inbox", current: true },
  { label: "Connect a repository", description: "Create your first project" },
  { label: "Run your first scan", description: "Watch scanners report live" },
  { label: "Review findings", description: "Triage what matters and finish setup" },
];

/**
 * RegistrationSuccess — email verification handoff.
 * Keeps the resend cooldown and feedback behavior, restyled flat.
 */
export const RegistrationSuccess = ({
  email,
  onSwitchToLogin,
  onSwitchToRegister,
  onResendVerification,
}) => {
  const [isResending, setIsResending] = useState(false);
  const [resendSuccess, setResendSuccess] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

  useEffect(() => {
    if (cooldownSeconds > 0) {
      const timer = setTimeout(() => setCooldownSeconds(cooldownSeconds - 1), 1000);
      return () => clearTimeout(timer);
    }
  }, [cooldownSeconds]);

  const handleResendEmail = async () => {
    if (isResending || cooldownSeconds > 0) return;

    setIsResending(true);
    setResendSuccess(false);

    try {
      await onResendVerification(email);
      setResendSuccess(true);
      setCooldownSeconds(60);
      toast.success("Verification email resent. Check your inbox.");
    } catch (error) {
      toast.error(error?.response?.data?.detail || "Failed to resend verification email");
    } finally {
      setIsResending(false);
    }
  };

  const isCoolingDown = isResending || cooldownSeconds > 0;

  const resendLabel = () => {
    if (isResending) {
      return (
        <>
          <ArrowPathIcon className="mr-2 h-4 w-4 animate-spin" />
          Sending…
        </>
      );
    }
    if (cooldownSeconds > 0) return `Resend available in ${cooldownSeconds}s`;
    if (resendSuccess) {
      return (
        <>
          <CheckCircleIcon className="mr-2 h-4 w-4" />
          Sent — resend again
        </>
      );
    }
    return "Resend verification email";
  };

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
        <CheckCircleIcon className="h-5 w-5 text-brass-300" />
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-6"
      >
        <p className="eyebrow mb-3 text-brass-400/80">Account created · Step 1 of 4</p>
        <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white">
          Verify your email
        </h2>
        <p className="mt-3 text-xs leading-relaxed text-gray-500">
          Your account is created. Confirm this address to unlock sign-in and start the setup guide.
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
        className={`mb-6 rounded-panel border p-4 transition-colors ${
          resendSuccess
            ? "border-emerald-500/25 bg-emerald-500/[0.06]"
            : "border-gray-800/80 bg-transparent"
        }`}
      >
        {resendSuccess ? (
          <>
            <div className="mb-2 flex items-center gap-2">
              <CheckCircleIcon className="h-4 w-4 text-emerald-400" />
              <span className="text-xs font-medium text-emerald-300">Email resent</span>
            </div>
            <p className="text-xs leading-relaxed text-gray-400">
              Another verification email is on its way. Check your inbox and spam folder.
            </p>
          </>
        ) : (
          <>
            <p className="text-xs leading-relaxed text-gray-400">
              Open the verification link in the email to activate your account. The link remains
              valid for 2 hours.
            </p>
            <p className="mt-2 text-[11px] text-gray-600">
              Nothing after a few minutes? Check spam, then resend below.
            </p>
          </>
        )}
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-6 border-t border-gray-800/80 pt-5"
      >
        <p className="eyebrow mb-3">What happens next</p>
        <ol className="space-y-2.5">
          {NEXT_STEPS.map((step, index) => (
            <li key={step.label} className="flex items-start gap-3">
              <span
                className={`mt-0.5 flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full border font-mono text-[9px] ${
                  step.current
                    ? "border-brass-500/40 bg-brass-500/10 text-brass-300"
                    : "border-gray-800 text-gray-600"
                }`}
                aria-hidden="true"
              >
                {index + 1}
              </span>
              <div className="min-w-0">
                <p
                  className={`text-xs font-medium ${
                    step.current ? "text-brass-200" : "text-gray-300"
                  }`}
                >
                  {step.label}
                </p>
                <p className="text-[11px] text-gray-600">{step.description}</p>
              </div>
            </li>
          ))}
        </ol>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
      >
        <button
          type="button"
          onClick={handleResendEmail}
          disabled={isCoolingDown}
          className={`mb-3 flex w-full items-center justify-center rounded-onyx px-4 py-2.5 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 ${
            isCoolingDown
              ? "cursor-not-allowed border border-gray-800 text-gray-600"
              : "border border-gray-700 text-gray-200 hover:border-brass-500/40 hover:text-white"
          }`}
        >
          {resendLabel()}
        </button>
        <button
          type="button"
          onClick={onSwitchToLogin}
          className="w-full rounded-sm py-2 text-xs text-gray-500 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          Already verified? Sign in
        </button>
        {onSwitchToRegister && (
          <p className="mt-2 text-center text-[11px] leading-relaxed text-gray-600">
            Wrong address?{" "}
            <button
              type="button"
              onClick={onSwitchToRegister}
              className="rounded-sm text-gray-400 underline underline-offset-2 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
            >
              Start over
            </button>{" "}
            with a different email.
          </p>
        )}
      </motion.div>
    </motion.div>
  );
};
