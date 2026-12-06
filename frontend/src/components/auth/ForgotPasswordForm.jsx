import { useState } from "react";
import { motion } from "framer-motion";
import { EnvelopeIcon, ArrowRightIcon } from "@heroicons/react/24/outline";
import { Button, Input } from "../ui/StyleComponents";
import { useAuth } from "./AuthContext";

export const ForgotPasswordForm = ({ onSuccess, onSwitchToLogin }) => {
  const [email, setEmail] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const { requestPasswordReset } = useAuth();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setIsLoading(true);

    try {
      await requestPasswordReset(email);
      onSuccess && onSuccess(email);
    } catch (error) {
      // Error is handled in the context
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <motion.div
      className="p-6 sm:p-8"
      initial="hidden"
      animate="visible"
      variants={{
        hidden: {},
        visible: { transition: { staggerChildren: 0.04 } },
      }}
    >
      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mb-7"
      >
        <p className="eyebrow mb-3 text-brass-400/80">Account recovery</p>
        <h2 className="font-display text-3xl leading-[1.02] tracking-tight text-white">
          Reset your password
        </h2>
        <p className="mt-2 text-xs leading-relaxed text-gray-500">
          Enter the email on your account and we'll send a single-use reset link.
        </p>
      </motion.div>

      <motion.form
        onSubmit={handleSubmit}
        className="space-y-6"
        initial="hidden"
        animate="visible"
        variants={{
          hidden: {},
          visible: { transition: { staggerChildren: 0.04 } },
        }}
      >
        <motion.div
          variants={{
            hidden: { opacity: 0, y: 8 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <label className="mb-2 flex items-center gap-2 text-[11px] font-medium uppercase tracking-[0.08em] text-gray-400">
            <EnvelopeIcon className="h-3.5 w-3.5 text-brass-400" />
            Email address
          </label>
          <Input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="your@email.com"
            required
            aria-required="true"
            autoComplete="email"
          />
        </motion.div>

        <motion.div
          variants={{
            hidden: { opacity: 0, y: 8 },
            visible: { opacity: 1, y: 0 },
          }}
        >
          <Button
            type="submit"
            disabled={isLoading}
            size="lg"
            rightIcon={isLoading ? undefined : <ArrowRightIcon className="w-4 h-4" />}
            isLoading={isLoading}
            className="w-full"
          >
            Send reset link
          </Button>
        </motion.div>
      </motion.form>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 8 },
          visible: { opacity: 1, y: 0 },
        }}
        className="mt-7 text-center"
      >
        <button
          type="button"
          onClick={onSwitchToLogin}
          className="rounded-sm text-xs font-medium text-brass-300 transition-colors hover:text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-950"
        >
          ← Back to sign in
        </button>
      </motion.div>
    </motion.div>
  );
};
