import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  KeyIcon,
  ShieldCheckIcon,
  ClockIcon,
  FingerPrintIcon,
  LockClosedIcon,
  EyeIcon,
  EyeSlashIcon,
  CheckCircleIcon,
  XMarkIcon,
  ArrowPathIcon,
  ShieldExclamationIcon,
  DevicePhoneMobileIcon,
  ComputerDesktopIcon,
  MapPinIcon,
  QrCodeIcon,
  ArrowRightOnRectangleIcon,
} from "@heroicons/react/24/outline";
import { CheckIcon } from "@heroicons/react/24/solid";
import toast from "@/lib/toast";
import QRCode from "qrcode";
import { useAuth } from "./AuthContext";
import { authAPI, getApiErrorMessage } from "../../services/api";

const inputClass =
  "w-full rounded-onyx border border-gray-700 bg-[#0b0c0d] px-3.5 py-2.5 text-sm text-white placeholder-gray-600 transition-colors focus:border-brass-500 focus:outline-none focus:ring-1 focus:ring-brass-500/30";

const panelClass = "rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 sm:p-6";

const primaryButton =
  "inline-flex items-center justify-center gap-2 rounded-onyx bg-brass-500 px-4 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50";

const secondaryButton =
  "inline-flex items-center justify-center gap-2 rounded-onyx border border-gray-700 px-4 py-2.5 text-[13px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50";

const dangerOutlineButton =
  "inline-flex items-center justify-center gap-2 rounded-onyx border border-red-900/60 px-4 py-2.5 text-[13px] font-medium text-red-300 transition-colors hover:border-red-800 hover:bg-red-950/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50";

const eyebrowClass = "font-mono text-[9px] uppercase tracking-[0.14em] text-gray-500";

const staggerVariants = {
  hidden: { opacity: 0, y: 8 },
  visible: (i) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.04, duration: 0.2 },
  }),
};

export const SecuritySettings = ({ securityScore, getSecurityScoreColor, onLogout }) => {
  const { resendVerificationEmail: _resendVerificationEmail, refreshUserProfile } = useAuth();

  const [passwordData, setPasswordData] = useState({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [showPasswords, setShowPasswords] = useState({
    current: false,
    new: false,
    confirm: false,
  });
  const [isChangingPassword, setIsChangingPassword] = useState(false);

  const [twoFactorEnabled, setTwoFactorEnabled] = useState(false);
  const [twoFactorSetupData, setTwoFactorSetupData] = useState(null);
  const [twoFactorCode, setTwoFactorCode] = useState("");
  const [showTwoFactorSetup, setShowTwoFactorSetup] = useState(false);
  const [showTwoFactorDisable, setShowTwoFactorDisable] = useState(false);
  const [disableCode, setDisableCode] = useState("");
  const [processing2FA, setProcessing2FA] = useState(false);
  const [backupCodesRemaining, setBackupCodesRemaining] = useState(0);

  const [activeSessions, setActiveSessions] = useState([]);
  const [revokingSession, setRevokingSession] = useState(null);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loading2FA, setLoading2FA] = useState(true);

  useEffect(() => {
    const fetch2FAStatus = async () => {
      try {
        setLoading2FA(true);
        const status = await authAPI.get2FAStatus();
        setTwoFactorEnabled(status.enabled);
        setBackupCodesRemaining(status.backup_codes_remaining || 0);
      } catch (error) {
        console.debug("Could not fetch 2FA status:", error);
      } finally {
        setLoading2FA(false);
      }
    };
    fetch2FAStatus();
  }, []);

  useEffect(() => {
    const fetchSessions = async () => {
      try {
        setLoadingSessions(true);
        const sessions = await authAPI.getSessions();
        setActiveSessions(
          sessions.map((session) => ({
            id: session.session_id,
            device: session.device || "Unknown Device",
            browser: session.browser || "Unknown Browser",
            location: session.location || "Unknown Location",
            ip: session.ip_address,
            current: session.is_current,
            lastActive: session.is_current ? "Now" : formatRelativeTime(session.last_active),
            createdAt: session.created_at,
          }))
        );
      } catch (error) {
        setActiveSessions([]);
      } finally {
        setLoadingSessions(false);
      }
    };
    fetchSessions();
  }, []);

  const formatRelativeTime = (dateString) => {
    if (!dateString) return "Unknown";
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now - date;
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);
    if (diffMins < 1) return "Just now";
    if (diffMins < 60) return `${diffMins} min${diffMins > 1 ? "s" : ""} ago`;
    if (diffHours < 24) return `${diffHours} hour${diffHours > 1 ? "s" : ""} ago`;
    return `${diffDays} day${diffDays > 1 ? "s" : ""} ago`;
  };

  const handlePasswordInputChange = (e) => {
    const { name, value } = e.target;
    setPasswordData((prev) => ({ ...prev, [name]: value }));
  };

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    if (passwordData.new_password !== passwordData.confirm_password) {
      toast.error("New passwords don't match");
      return;
    }
    if (passwordData.new_password.length < 8) {
      toast.error("Password must be at least 8 characters long");
      return;
    }
    setIsChangingPassword(true);
    try {
      await authAPI.changePassword({
        current_password: passwordData.current_password,
        new_password: passwordData.new_password,
      });
      toast.success("Password changed successfully!");
      setPasswordData({ current_password: "", new_password: "", confirm_password: "" });
    } catch (error) {
      const errorMsg = getApiErrorMessage(error, "Failed to change password");
      if (error.response?.status === 422 || errorMsg.toLowerCase().includes("password must")) {
        toast.error("Please ensure your password meets all requirements");
      } else {
        toast.error(errorMsg);
      }
    } finally {
      setIsChangingPassword(false);
    }
  };

  const handleSetup2FA = async () => {
    try {
      setProcessing2FA(true);
      const setupData = await authAPI.setup2FA();
      const qrDataUrl = await QRCode.toDataURL(setupData.qr_code_url, {
        width: 288,
        margin: 1,
        color: { dark: "#0b0c0d", light: "#f4f1ea" },
      });
      setTwoFactorSetupData({ ...setupData, qr_data_url: qrDataUrl });
      setShowTwoFactorSetup(true);
    } catch (error) {
      toast.error(getApiErrorMessage(error, "Failed to setup 2FA"));
    } finally {
      setProcessing2FA(false);
    }
  };

  const handleEnable2FA = async () => {
    if (!twoFactorCode || twoFactorCode.length !== 6) {
      toast.error("Please enter a valid 6-digit code");
      return;
    }
    try {
      setProcessing2FA(true);
      await authAPI.enable2FA(twoFactorCode);
      setTwoFactorEnabled(true);
      setShowTwoFactorSetup(false);
      setTwoFactorCode("");
      setTwoFactorSetupData(null);
      toast.success("Two-factor authentication enabled successfully!");
      if (refreshUserProfile) refreshUserProfile();
    } catch (error) {
      toast.error(getApiErrorMessage(error, "Invalid verification code"));
    } finally {
      setProcessing2FA(false);
    }
  };

  const handleDisable2FA = async () => {
    if (!disableCode || disableCode.length < 6) {
      toast.error("Please enter a valid code");
      return;
    }
    try {
      setProcessing2FA(true);
      await authAPI.disable2FA(disableCode);
      setTwoFactorEnabled(false);
      setShowTwoFactorDisable(false);
      setDisableCode("");
      toast.success("Two-factor authentication disabled");
      if (refreshUserProfile) refreshUserProfile();
    } catch (error) {
      toast.error(getApiErrorMessage(error, "Invalid verification code"));
    } finally {
      setProcessing2FA(false);
    }
  };

  const handleRevokeSession = async (sessionId) => {
    try {
      setRevokingSession(sessionId);
      await authAPI.revokeSession(sessionId);
      setActiveSessions((prev) => prev.filter((s) => s.id !== sessionId));
      toast.success("Session terminated");
    } catch (error) {
      toast.error(getApiErrorMessage(error, "Failed to terminate session"));
    } finally {
      setRevokingSession(null);
    }
  };

  const handleRevokeAllSessions = async () => {
    if (!confirm("Are you sure you want to terminate all other sessions?")) return;
    try {
      setRevokingSession("all");
      const result = await authAPI.revokeAllOtherSessions();
      setActiveSessions((prev) => prev.filter((s) => s.current));
      toast.success(result.message || "All other sessions terminated");
    } catch (error) {
      toast.error("Failed to terminate sessions");
    } finally {
      setRevokingSession(null);
    }
  };

  const getPasswordStrength = (password) => {
    if (!password) return { strength: 0, label: "", color: "" };
    let strength = 0;
    if (password.length >= 8) strength++;
    if (/[a-z]/.test(password)) strength++;
    if (/[A-Z]/.test(password)) strength++;
    if (/[0-9]/.test(password)) strength++;
    if (/[^a-zA-Z0-9]/.test(password)) strength++;
    const levels = [
      { label: "Very weak", color: "bg-red-500" },
      { label: "Weak", color: "bg-amber-500" },
      { label: "Fair", color: "bg-brass-400" },
      { label: "Good", color: "bg-emerald-400" },
      { label: "Strong", color: "bg-emerald-500" },
    ];
    return { strength, ...levels[Math.min(strength - 1, 4)] };
  };

  const passwordStrength = getPasswordStrength(passwordData.new_password);
  const scoreTone = getSecurityScoreColor(securityScore.score);
  const completedFactors = securityScore.factors.filter((f) => f.completed).length;

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      className="space-y-4"
      variants={{ visible: { transition: { staggerChildren: 0.03 } } }}
    >
      {/* Security overview */}
      <motion.div custom={0} variants={staggerVariants}>
        <div className={panelClass}>
          <div className="flex flex-wrap items-center justify-between gap-5">
            <div className="flex items-center gap-4">
              <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/10">
                <ShieldCheckIcon className="h-5 w-5 text-brass-300" aria-hidden="true" />
              </div>
              <div>
                <p className="eyebrow text-gray-500">Security posture</p>
                <p className="mt-1 text-xs text-gray-500">
                  {completedFactors} of {securityScore.factors.length} security measures active
                </p>
              </div>
            </div>
            <div className="flex items-center gap-4">
              <div className="text-right">
                <p className={`data-num text-3xl leading-none ${scoreTone.text}`}>
                  {securityScore.score}
                  <span className="ml-0.5 text-sm text-gray-600">/100</span>
                </p>
                <p className="mt-1 font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600">
                  Overall score
                </p>
              </div>
              <div className="hidden gap-1.5 md:flex">
                {securityScore.factors.map((factor, i) => (
                  <span
                    key={i}
                    className={`h-1.5 w-1.5 rounded-full ${
                      factor.completed ? "bg-emerald-400" : "bg-gray-700"
                    }`}
                    title={factor.name}
                  />
                ))}
              </div>
            </div>
          </div>
          <div className="mt-5 h-1 overflow-hidden rounded-full bg-gray-800">
            <div
              className={`h-full rounded-full ${scoreTone.bg} transition-all duration-700`}
              style={{ width: `${securityScore.score}%` }}
            />
          </div>
        </div>
      </motion.div>

      {/* Two-factor authentication */}
      <motion.div custom={1} variants={staggerVariants}>
        <div className={panelClass}>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-4">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d]">
                <FingerPrintIcon className="h-5 w-5 text-brass-300" aria-hidden="true" />
              </div>
              <div className="max-w-lg">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-medium text-white">Two-factor authentication</h3>
                  {loading2FA ? (
                    <span className="rounded-full border border-gray-800 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-gray-500">
                      Loading
                    </span>
                  ) : twoFactorEnabled ? (
                    <span className="rounded-full border border-emerald-900/50 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-emerald-300">
                      Active
                    </span>
                  ) : (
                    <span className="rounded-full border border-gray-800 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-gray-500">
                      Off
                    </span>
                  )}
                </div>
                <p className="mt-2 text-xs leading-relaxed text-gray-500">
                  Add an extra layer of security to your account by requiring a verification code in
                  addition to your password.
                </p>
                {!twoFactorEnabled && !loading2FA && (
                  <p className="mt-2 flex items-center gap-1.5 text-[11px] text-amber-300/80">
                    <ShieldExclamationIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    Enabling 2FA increases your security score by 30 points
                  </p>
                )}
                {twoFactorEnabled && backupCodesRemaining > 0 && (
                  <p className="mt-2 flex items-center gap-1.5 text-[11px] text-gray-500">
                    <KeyIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    {backupCodesRemaining} backup codes remaining
                  </p>
                )}
              </div>
            </div>

            {loading2FA ? (
              <div className="h-9 w-24 animate-pulse rounded-onyx bg-gray-800" />
            ) : twoFactorEnabled ? (
              <button
                onClick={() => setShowTwoFactorDisable(true)}
                disabled={processing2FA}
                className={dangerOutlineButton}
              >
                {processing2FA ? "Processing..." : "Disable"}
              </button>
            ) : (
              <button
                onClick={handleSetup2FA}
                disabled={processing2FA}
                className="inline-flex items-center justify-center gap-2 rounded-onyx border border-brass-500/30 px-4 py-2.5 text-[13px] font-medium text-brass-300 transition-colors hover:border-brass-500/60 hover:bg-brass-500/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {processing2FA ? "Setting up..." : "Enable 2FA"}
              </button>
            )}
          </div>

          <AnimatePresence>
            {showTwoFactorSetup && twoFactorSetupData && (
              <motion.div
                key="2fa-setup"
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="overflow-hidden"
              >
                <div className="mt-5 rounded-onyx border border-brass-500/20 bg-[#0b0c0d] p-5">
                  <h5 className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.14em] text-brass-300/80">
                    <QrCodeIcon className="h-4 w-4" aria-hidden="true" />
                    Setup · authenticator app
                  </h5>
                  <div className="mt-4 space-y-5">
                    <div className="text-center">
                      <p className="mb-3 text-xs text-gray-500">
                        Scan this QR code with your authenticator app (Google Authenticator, Authy,
                        etc.)
                      </p>
                      <div className="inline-block rounded-onyx border border-gray-800 bg-[#f4f1ea] p-3">
                        {twoFactorSetupData.qr_data_url && (
                          <img
                            src={twoFactorSetupData.qr_data_url}
                            alt="2FA QR Code"
                            className="h-36 w-36"
                          />
                        )}
                      </div>
                    </div>
                    <div className="text-center">
                      <p className={`${eyebrowClass} mb-2`}>Or enter this secret manually</p>
                      <code className="inline-block rounded-onyx border border-gray-800 bg-[#111214] px-3 py-1.5 font-mono text-sm text-brass-200">
                        {twoFactorSetupData.secret}
                      </code>
                    </div>
                    <div className="rounded-onyx border border-amber-900/40 bg-amber-950/10 p-3">
                      <p className="mb-2 flex items-center gap-1.5 font-mono text-[9px] uppercase tracking-[0.12em] text-amber-300">
                        <ShieldExclamationIcon className="h-3.5 w-3.5" aria-hidden="true" />
                        Save these backup codes
                      </p>
                      <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
                        {twoFactorSetupData.backup_codes.map((code, i) => (
                          <code
                            key={i}
                            className="rounded border border-gray-800 bg-[#111214] px-2 py-1 text-center font-mono text-xs text-gray-300"
                          >
                            {code}
                          </code>
                        ))}
                      </div>
                    </div>
                    <div>
                      <label
                        htmlFor="two-factor-code"
                        className="mb-2 block text-xs font-medium text-gray-300"
                      >
                        Enter the 6-digit code from your app
                      </label>
                      <input
                        id="two-factor-code"
                        type="text"
                        value={twoFactorCode}
                        onChange={(e) =>
                          setTwoFactorCode(e.target.value.replace(/\D/g, "").slice(0, 6))
                        }
                        placeholder="000000"
                        className={`${inputClass} py-3 text-center font-mono text-xl tracking-[0.3em]`}
                        maxLength={6}
                        inputMode="numeric"
                      />
                    </div>
                    <div className="flex gap-2.5">
                      <button
                        onClick={() => {
                          setShowTwoFactorSetup(false);
                          setTwoFactorSetupData(null);
                          setTwoFactorCode("");
                        }}
                        className={`${secondaryButton} flex-1`}
                      >
                        Cancel
                      </button>
                      <button
                        onClick={handleEnable2FA}
                        disabled={twoFactorCode.length !== 6 || processing2FA}
                        className={`${primaryButton} flex-1`}
                      >
                        {processing2FA ? "Verifying..." : "Verify & enable"}
                      </button>
                    </div>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <AnimatePresence>
            {showTwoFactorDisable && (
              <motion.div
                key="2fa-disable"
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                className="overflow-hidden"
              >
                <div className="mt-5 rounded-onyx border border-red-900/40 bg-[#0b0c0d] p-5">
                  <h5 className="flex items-center gap-2 font-mono text-[9px] uppercase tracking-[0.14em] text-red-300">
                    <ShieldExclamationIcon className="h-4 w-4" aria-hidden="true" />
                    Disable two-factor authentication
                  </h5>
                  <div className="mt-4 space-y-4">
                    <div className="rounded-onyx border border-red-900/40 bg-red-950/10 p-3">
                      <p className="text-xs leading-relaxed text-red-300/90">
                        Disabling 2FA will make your account less secure. You'll need to enter your
                        current 2FA code or a backup code to confirm.
                      </p>
                    </div>
                    <div>
                      <label
                        htmlFor="disable-2fa-code"
                        className="mb-2 block text-xs font-medium text-gray-300"
                      >
                        Enter your 2FA code or backup code
                      </label>
                      <input
                        id="disable-2fa-code"
                        type="text"
                        value={disableCode}
                        onChange={(e) =>
                          setDisableCode(
                            e.target.value
                              .replace(/[^a-zA-Z0-9]/g, "")
                              .slice(0, 8)
                              .toUpperCase()
                          )
                        }
                        placeholder="000000 or BACKUP"
                        className={`${inputClass} py-3 text-center font-mono text-lg uppercase tracking-[0.25em]`}
                        maxLength={8}
                        autoFocus
                      />
                      <p className="mt-2 text-center text-[11px] text-gray-600">
                        Enter a 6-digit code from your authenticator app or an 8-character backup
                        code
                      </p>
                    </div>
                    <div className="flex gap-2.5">
                      <button
                        onClick={() => {
                          setShowTwoFactorDisable(false);
                          setDisableCode("");
                        }}
                        className={`${secondaryButton} flex-1`}
                      >
                        Cancel
                      </button>
                      <button
                        onClick={handleDisable2FA}
                        disabled={disableCode.length < 6 || processing2FA}
                        className={`inline-flex flex-1 items-center justify-center gap-2 rounded-onyx border border-red-900/60 bg-red-950/20 px-4 py-2.5 text-[13px] font-medium text-red-300 transition-colors hover:border-red-800 hover:bg-red-950/40 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50`}
                      >
                        {processing2FA ? "Disabling..." : "Disable 2FA"}
                      </button>
                    </div>
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </motion.div>

      {/* Active sessions */}
      <motion.div custom={2} variants={staggerVariants}>
        <div className={panelClass}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d]">
                <DevicePhoneMobileIcon className="h-5 w-5 text-brass-300" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-medium text-white">Active sessions</h3>
                <p className="mt-0.5 text-xs text-gray-500">
                  {loadingSessions
                    ? "Loading..."
                    : `${activeSessions.length} device${activeSessions.length !== 1 ? "s" : ""} signed in`}
                </p>
              </div>
            </div>
            {activeSessions.length > 1 && (
              <button
                onClick={handleRevokeAllSessions}
                disabled={revokingSession === "all"}
                className="rounded-onyx border border-red-900/60 px-3 py-2 text-[12px] font-medium text-red-300 transition-colors hover:border-red-800 hover:bg-red-950/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {revokingSession === "all" ? "Signing out..." : "Sign out all others"}
              </button>
            )}
          </div>

          <div className="mt-5 space-y-2">
            {loadingSessions ? (
              <div className="space-y-2">
                {[1, 2].map((i) => (
                  <div
                    key={i}
                    className="flex animate-pulse items-center gap-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4"
                  >
                    <div className="h-9 w-9 rounded-onyx bg-gray-800" />
                    <div className="flex-1 space-y-2">
                      <div className="h-3 w-1/3 rounded bg-gray-800" />
                      <div className="h-2.5 w-1/2 rounded bg-gray-800" />
                    </div>
                  </div>
                ))}
              </div>
            ) : activeSessions.length === 0 ? (
              <div className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-8 text-center">
                <DevicePhoneMobileIcon
                  className="mx-auto h-8 w-8 text-gray-700"
                  aria-hidden="true"
                />
                <p className="mt-2 text-xs text-gray-500">No active sessions found</p>
              </div>
            ) : (
              activeSessions.map((session) => (
                <div
                  key={session.id}
                  className={`flex flex-wrap items-center justify-between gap-3 rounded-onyx border px-4 py-3.5 ${
                    session.current
                      ? "border-brass-500/20 bg-brass-500/[0.04]"
                      : "border-gray-800 bg-[#0b0c0d]"
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div
                      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-onyx border ${
                        session.current
                          ? "border-brass-500/25 bg-brass-500/10"
                          : "border-gray-800 bg-[#111214]"
                      }`}
                    >
                      {session.device?.toLowerCase().includes("iphone") ||
                      session.device?.toLowerCase().includes("android") ||
                      session.device?.toLowerCase().includes("mobile") ? (
                        <DevicePhoneMobileIcon
                          className={`h-4 w-4 ${session.current ? "text-brass-300" : "text-gray-500"}`}
                          aria-hidden="true"
                        />
                      ) : (
                        <ComputerDesktopIcon
                          className={`h-4 w-4 ${session.current ? "text-brass-300" : "text-gray-500"}`}
                          aria-hidden="true"
                        />
                      )}
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="truncate text-[13px] font-medium text-gray-100">
                          {session.device}
                        </p>
                        <span className="text-gray-700" aria-hidden="true">
                          &middot;
                        </span>
                        <p className="truncate text-xs text-gray-500">{session.browser}</p>
                        {session.current && (
                          <span className="rounded-full border border-emerald-900/50 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-emerald-300">
                            Current
                          </span>
                        )}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] text-gray-600">
                        <span className="inline-flex items-center gap-1">
                          <MapPinIcon className="h-3 w-3" aria-hidden="true" />
                          {session.location}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <ClockIcon className="h-3 w-3" aria-hidden="true" />
                          {session.lastActive}
                        </span>
                        {session.ip && <span>{session.ip}</span>}
                      </div>
                    </div>
                  </div>
                  {!session.current && (
                    <button
                      onClick={() => handleRevokeSession(session.id)}
                      disabled={revokingSession === session.id}
                      aria-label={`Sign out ${session.device}`}
                      className="rounded-onyx p-2 text-gray-500 transition-colors hover:bg-red-950/20 hover:text-red-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 disabled:opacity-50"
                    >
                      {revokingSession === session.id ? (
                        <ArrowPathIcon className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : (
                        <XMarkIcon className="h-4 w-4" aria-hidden="true" />
                      )}
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </motion.div>

      {/* Change password */}
      <motion.div custom={3} variants={staggerVariants}>
        <div className={panelClass}>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-gray-800 bg-[#0b0c0d]">
              <LockClosedIcon className="h-5 w-5 text-brass-300" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-sm font-medium text-white">Change password</h3>
              <p className="mt-0.5 text-xs text-gray-500">
                Keep your account secure with a strong password
              </p>
            </div>
          </div>

          <form onSubmit={handlePasswordChange} className="mt-5 space-y-4">
            <div>
              <label
                htmlFor="current-password"
                className="mb-2 flex items-center gap-2 text-xs font-medium text-gray-300"
              >
                <KeyIcon className="h-3.5 w-3.5 text-gray-500" aria-hidden="true" />
                Current password
              </label>
              <div className="relative">
                <input
                  id="current-password"
                  type={showPasswords.current ? "text" : "password"}
                  name="current_password"
                  value={passwordData.current_password}
                  onChange={handlePasswordInputChange}
                  className={`${inputClass} pr-11`}
                  placeholder="Enter current password"
                  required
                  aria-required="true"
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPasswords((prev) => ({ ...prev, current: !prev.current }))}
                  aria-label={
                    showPasswords.current ? "Hide current password" : "Show current password"
                  }
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-sm p-1.5 text-gray-500 transition-colors hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  {showPasswords.current ? (
                    <EyeSlashIcon className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <EyeIcon className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
            </div>

            <div>
              <label
                htmlFor="new-password"
                className="mb-2 flex items-center gap-2 text-xs font-medium text-gray-300"
              >
                <FingerPrintIcon className="h-3.5 w-3.5 text-gray-500" aria-hidden="true" />
                New password
              </label>
              <div className="relative">
                <input
                  id="new-password"
                  type={showPasswords.new ? "text" : "password"}
                  name="new_password"
                  value={passwordData.new_password}
                  onChange={handlePasswordInputChange}
                  className={`${inputClass} pr-11`}
                  placeholder="Enter new password"
                  required
                  aria-required="true"
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPasswords((prev) => ({ ...prev, new: !prev.new }))}
                  aria-label={showPasswords.new ? "Hide new password" : "Show new password"}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-sm p-1.5 text-gray-500 transition-colors hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  {showPasswords.new ? (
                    <EyeSlashIcon className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <EyeIcon className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              {passwordData.new_password && (
                <div className="mt-3 space-y-2">
                  <div className="flex gap-1.5">
                    {[1, 2, 3, 4, 5].map((level) => (
                      <div
                        key={level}
                        className={`h-1 flex-1 rounded-full transition-colors duration-300 ${
                          level <= passwordStrength.strength
                            ? passwordStrength.color
                            : "bg-gray-800"
                        }`}
                      />
                    ))}
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[11px] text-gray-500">
                      Strength:{" "}
                      <span
                        className={
                          passwordStrength.strength >= 4
                            ? "text-emerald-300"
                            : passwordStrength.strength >= 3
                              ? "text-brass-300"
                              : "text-red-300"
                        }
                      >
                        {passwordStrength.label}
                      </span>
                    </p>
                    <div className="flex gap-1.5">
                      {[
                        { label: "8+", active: passwordData.new_password.length >= 8 },
                        { label: "a-z", active: /[a-z]/.test(passwordData.new_password) },
                        { label: "A-Z", active: /[A-Z]/.test(passwordData.new_password) },
                        { label: "0-9", active: /[0-9]/.test(passwordData.new_password) },
                        { label: "@#$", active: /[^a-zA-Z0-9]/.test(passwordData.new_password) },
                      ].map((req) => (
                        <span
                          key={req.label}
                          className={`rounded border px-1.5 py-0.5 font-mono text-[9px] ${
                            req.active
                              ? "border-emerald-900/50 text-emerald-300"
                              : "border-gray-800 text-gray-600"
                          }`}
                        >
                          {req.label}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>

            <div>
              <label
                htmlFor="confirm-password"
                className="mb-2 flex items-center gap-2 text-xs font-medium text-gray-300"
              >
                <CheckCircleIcon className="h-3.5 w-3.5 text-gray-500" aria-hidden="true" />
                Confirm new password
              </label>
              <div className="relative">
                <input
                  id="confirm-password"
                  type={showPasswords.confirm ? "text" : "password"}
                  name="confirm_password"
                  value={passwordData.confirm_password}
                  onChange={handlePasswordInputChange}
                  className={`${inputClass} pr-11 ${
                    passwordData.confirm_password &&
                    passwordData.new_password !== passwordData.confirm_password
                      ? "border-red-800 focus:border-red-700 focus:ring-red-900/30"
                      : passwordData.confirm_password &&
                          passwordData.new_password === passwordData.confirm_password
                        ? "border-emerald-900/60 focus:border-emerald-700 focus:ring-emerald-900/30"
                        : ""
                  }`}
                  placeholder="Confirm new password"
                  required
                  aria-required="true"
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPasswords((prev) => ({ ...prev, confirm: !prev.confirm }))}
                  aria-label={showPasswords.confirm ? "Hide password" : "Show password"}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-sm p-1.5 text-gray-500 transition-colors hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  {showPasswords.confirm ? (
                    <EyeSlashIcon className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <EyeIcon className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              {passwordData.confirm_password &&
                passwordData.new_password !== passwordData.confirm_password && (
                  <p className="mt-2 flex items-center gap-1.5 text-[11px] text-red-300">
                    <XMarkIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    Passwords don't match
                  </p>
                )}
              {passwordData.confirm_password &&
                passwordData.new_password === passwordData.confirm_password && (
                  <p className="mt-2 flex items-center gap-1.5 text-[11px] text-emerald-300">
                    <CheckIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    Passwords match
                  </p>
                )}
            </div>

            <button
              type="submit"
              disabled={
                isChangingPassword ||
                !passwordData.current_password ||
                !passwordData.new_password ||
                passwordData.new_password !== passwordData.confirm_password
              }
              className={`${primaryButton} w-full py-3`}
            >
              {isChangingPassword ? (
                <>
                  <ArrowPathIcon className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Updating password...
                </>
              ) : (
                <>
                  <ShieldCheckIcon className="h-4 w-4" aria-hidden="true" />
                  Update password
                </>
              )}
            </button>
          </form>
        </div>
      </motion.div>

      {/* Sign out */}
      <motion.div custom={4} variants={staggerVariants}>
        <div className="flex flex-wrap items-start justify-between gap-4 rounded-panel border border-red-900/40 bg-red-950/[0.05] p-5">
          <div className="flex items-start gap-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-onyx border border-red-900/50 bg-red-950/20">
              <ArrowRightOnRectangleIcon className="h-5 w-5 text-red-300" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-sm font-medium text-white">Sign out</h3>
              <p className="mt-1 max-w-md text-xs leading-relaxed text-gray-500">
                Sign out from this device. You'll need to log in again to access your account.
              </p>
            </div>
          </div>
          <button onClick={onLogout} className={dangerOutlineButton}>
            <ArrowRightOnRectangleIcon className="h-4 w-4" aria-hidden="true" />
            Sign out
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
};
