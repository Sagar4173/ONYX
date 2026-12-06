import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import toast from "react-hot-toast";
import { XMarkIcon, ShieldCheckIcon } from "@heroicons/react/24/outline";
import { useAuth } from "./AuthContext";
import { OnyxLogo } from "../common";
import { LoginForm } from "./LoginForm";
import { RegisterForm } from "./RegisterForm";
import { ForgotPasswordForm } from "./ForgotPasswordForm";
import { ResetPasswordForm } from "./ResetPasswordForm";
import { RegistrationSuccess } from "./RegistrationSuccess";
import { ForgotPasswordSuccess } from "./ForgotPasswordSuccess";

const DEFAULT_STATS = { uptime: "99.9%", scansDaily: "—", organizations: "—" };

const fetchPublicStats = async () => {
  try {
    const res = await fetch("/api/stats/public");
    if (!res.ok) throw new Error("Failed");
    const data = await res.json();
    return {
      uptime: data.uptime != null ? `${data.uptime}%` : "99.9%",
      scansDaily: data.total_scans ? `${(data.total_scans / 30).toFixed(0)}K+` : "—",
      organizations: data.total_developers ? `${(data.total_developers / 10).toFixed(0)}+` : "—",
    };
  } catch {
    return DEFAULT_STATS;
  }
};

const getBrandingContent = (view) => {
  switch (view) {
    case "login":
      return {
        eyebrow: "Security Workspace",
        title: "Return to the work that matters.",
        subtitle:
          "Sign in to review findings, investigate evidence, and keep your security posture moving.",
        features: [
          {
            title: "Your workspace, preserved",
            description: "Projects, scans, and reports exactly where you left them.",
          },
          {
            title: "Live posture",
            description: "Scores and findings refresh as your scanners report in.",
          },
          {
            title: "Continuous protection",
            description: "Monitoring continues even while you are away.",
          },
        ],
      };
    case "register":
      return {
        eyebrow: "New Account",
        title: "Build a posture you can prove.",
        subtitle:
          "Bring your repositories into one instrument for scanning, triage, and remediation evidence.",
        features: [
          {
            title: "Start with evidence",
            description: "Every finding carries scanner, rule, and location context.",
          },
          {
            title: "One place to decide",
            description: "Triage, assign, and resolve without chasing spreadsheets.",
          },
          {
            title: "Built for review",
            description: "Export the record your auditors and customers expect.",
          },
        ],
      };
    case "forgot-password":
    case "reset-password":
      return {
        eyebrow: "Account Recovery",
        title: "Recover access without compromise.",
        subtitle:
          "We verify the request, issue a single-use link, and never expose your existing credentials.",
        features: [
          {
            title: "Verified request",
            description: "Recovery is bound to the address on your account.",
          },
          {
            title: "Single-use link",
            description: "The reset token expires after it is used once.",
          },
          {
            title: "No stored plaintext",
            description: "Passwords are hashed before they ever reach storage.",
          },
        ],
      };
    default:
      return {
        eyebrow: "Security Intelligence",
        title: "Clarity is a security control.",
        subtitle: "One instrument for scanning, investigation, and evidence.",
        features: [
          {
            title: "Scan",
            description: "Ten specialized scanners, one consistent record.",
          },
          {
            title: "Investigate",
            description: "Trace findings to the line of code that caused them.",
          },
          { title: "Remediate", description: "Fix, verify, and keep the proof." },
        ],
      };
  }
};

export const AuthModal = ({ isOpen, onClose, initialView = "login", resetToken = null }) => {
  const [currentView, setCurrentView] = useState(initialView);
  const [userEmail, setUserEmail] = useState("");
  const [stats, setStats] = useState(DEFAULT_STATS);
  const { resendVerificationEmail } = useAuth();

  useEffect(() => {
    let cancelled = false;
    fetchPublicStats().then((data) => {
      if (!cancelled) setStats(data);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (isOpen) {
      if (resetToken) {
        setCurrentView("reset-password");
      } else {
        setCurrentView(initialView);
      }
    }
  }, [isOpen, initialView, resetToken]);

  const handleLoginSuccess = () => {
    if (onClose) onClose();
  };

  const handleRegistrationSuccess = (email) => {
    setUserEmail(email);
    setCurrentView("registration-success");
  };

  const handleForgotPasswordSuccess = (email) => {
    setUserEmail(email);
    setCurrentView("forgot-password-success");
  };

  const handlePasswordResetSuccess = () => {
    setCurrentView("login");
    toast.success("Password reset successfully. Sign in with your new password.");
  };

  if (!isOpen) return null;

  const branding = getBrandingContent(currentView);

  const renderCurrentView = () => {
    switch (currentView) {
      case "login":
        return (
          <LoginForm
            onSuccess={handleLoginSuccess}
            onSwitchToRegister={() => setCurrentView("register")}
            onSwitchToForgotPassword={() => setCurrentView("forgot-password")}
          />
        );

      case "register":
        return (
          <RegisterForm
            onRegistrationSuccess={handleRegistrationSuccess}
            onSwitchToLogin={() => setCurrentView("login")}
          />
        );

      case "forgot-password":
        return (
          <ForgotPasswordForm
            onSuccess={handleForgotPasswordSuccess}
            onSwitchToLogin={() => setCurrentView("login")}
          />
        );

      case "reset-password":
        return (
          <ResetPasswordForm
            token={resetToken}
            onSuccess={handlePasswordResetSuccess}
            onSwitchToLogin={() => setCurrentView("login")}
          />
        );

      case "registration-success":
        return (
          <RegistrationSuccess
            email={userEmail}
            onSwitchToLogin={() => setCurrentView("login")}
            onResendVerification={resendVerificationEmail}
          />
        );

      case "forgot-password-success":
        return (
          <ForgotPasswordSuccess
            email={userEmail}
            onSwitchToLogin={() => setCurrentView("login")}
          />
        );

      default:
        return (
          <LoginForm
            onSuccess={handleLoginSuccess}
            onSwitchToRegister={() => setCurrentView("register")}
            onSwitchToForgotPassword={() => setCurrentView("forgot-password")}
          />
        );
    }
  };

  return (
    <div className="fixed inset-0 z-50 overflow-hidden bg-[#0b0c0d]">
      <div className="flex h-full">
        {/* Brand panel */}
        <div className="relative hidden w-1/2 flex-col justify-between overflow-hidden border-r border-gray-800/80 px-12 py-10 lg:flex xl:px-16">
          <div
            className="pointer-events-none absolute inset-0 opacity-70"
            style={{
              backgroundImage:
                "radial-gradient(ellipse 70% 40% at 20% 0%, rgba(211,167,71,0.08), transparent 70%), radial-gradient(circle at 1px 1px, rgba(244,241,234,0.035) 1px, transparent 0)",
              backgroundSize: "100% 100%, 30px 30px",
            }}
            aria-hidden="true"
          />

          <div className="relative">
            <div className="flex items-center gap-3">
              <OnyxLogo className="h-9 w-9" />
              <div>
                <p className="font-display text-2xl leading-none tracking-wide text-white">ONYX</p>
                <p className="mt-1 font-mono text-[9px] uppercase tracking-[0.22em] text-gray-500">
                  Security Intelligence
                </p>
              </div>
            </div>
          </div>

          <div className="relative max-w-[540px] py-10">
            <AnimatePresence mode="wait">
              <motion.div
                key={currentView}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.18 }}
              >
                <p className="eyebrow mb-4 text-brass-400/80">{branding.eyebrow}</p>
                <h1 className="font-display text-[3.2rem] leading-[1.02] tracking-tight text-white xl:text-[3.8rem]">
                  {branding.title}
                </h1>
                <p className="mt-5 max-w-md text-sm leading-relaxed text-gray-400">
                  {branding.subtitle}
                </p>
              </motion.div>
            </AnimatePresence>

            <div className="mt-10 space-y-0">
              {branding.features.map((feature, index) => (
                <motion.div
                  key={feature.title}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2, delay: 0.05 + index * 0.05 }}
                  className="flex gap-5 border-t border-gray-800/80 py-4"
                >
                  <span className="mt-0.5 font-mono text-[10px] text-brass-500">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <div>
                    <h3 className="text-[13px] font-medium text-gray-100">{feature.title}</h3>
                    <p className="mt-0.5 text-xs leading-relaxed text-gray-500">
                      {feature.description}
                    </p>
                  </div>
                </motion.div>
              ))}
            </div>
          </div>

          <div className="relative flex items-center gap-8 border-t border-gray-800/80 pt-6">
            {[
              [stats.uptime, "Uptime"],
              [stats.scansDaily, "Scans daily"],
              [stats.organizations, "Organizations"],
            ].map(([value, label]) => (
              <div key={label}>
                <p className="data-num text-lg text-gray-100">{value}</p>
                <p className="mt-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                  {label}
                </p>
              </div>
            ))}
          </div>
        </div>

        {/* Form panel */}
        <div className="relative flex w-full flex-col overflow-y-auto lg:w-1/2">
          <div className="flex items-center justify-between border-b border-gray-800/80 py-4 pl-5 pr-16 lg:hidden">
            <div className="flex items-center gap-2.5">
              <OnyxLogo variant="mini" className="h-7 w-7" />
              <span className="font-display text-xl tracking-wide text-white">ONYX</span>
            </div>
            <span className="hidden font-mono text-[9px] uppercase tracking-eyebrow text-gray-600 sm:inline">
              Security Intelligence
            </span>
          </div>

          <div className="flex flex-1 items-center justify-center px-5 py-10 sm:px-8 lg:px-12">
            <div className="w-full max-w-[420px]">
              <div className="overflow-hidden rounded-panel border border-gray-800/90 bg-[#101213] shadow-panel">
                <AnimatePresence mode="wait">
                  <motion.div
                    key={currentView}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.15 }}
                  >
                    {renderCurrentView()}
                  </motion.div>
                </AnimatePresence>
              </div>

              <p className="mt-5 flex items-center justify-center gap-2 text-center font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                <ShieldCheckIcon className="h-3.5 w-3.5 text-brass-500" aria-hidden="true" />
                Encrypted session · Least-privilege access
              </p>
            </div>
          </div>
        </div>
      </div>

      {onClose && (
        <button
          onClick={onClose}
          className="absolute right-4 top-4 z-50 rounded-onyx border border-gray-800 bg-[#0d0e0f] p-2 text-gray-500 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          aria-label="Close"
        >
          <XMarkIcon className="h-4 w-4" />
        </button>
      )}
    </div>
  );
};
