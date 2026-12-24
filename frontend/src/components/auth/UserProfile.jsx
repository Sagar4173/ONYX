import { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  UserCircleIcon,
  IdentificationIcon,
  PencilIcon,
  XMarkIcon,
  ShieldCheckIcon,
  BellIcon,
  CameraIcon,
  DocumentDuplicateIcon,
} from "@heroicons/react/24/outline";
import { CheckIcon } from "@heroicons/react/24/solid";
import toast from "react-hot-toast";
import { useAuth } from "./AuthContext";
import { authAPI } from "../../services/api";
import { SecuritySettings } from "./SecuritySettings";
import { NotificationPreferences } from "./NotificationPreferences";
import { ProfileInfo } from "./ProfileInfo";
import { AccountInfo } from "./AccountInfo";
import { AvatarCropModal } from "./AvatarCropModal";

/**
 * UserProfile Component
 * Comprehensive profile management modal with enhanced UI/UX
 */
export const UserProfile = ({ onClose }) => {
  const { user, updateProfile, logout, resendVerificationEmail, refreshUserProfile } = useAuth();
  const [activeTab, setActiveTab] = useState("profile");
  const [isEditing, setIsEditing] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);
  const [isClosing, setIsClosing] = useState(false);
  const [copied, setCopied] = useState(false);
  const fileInputRef = useRef(null);
  const [avatarPreview, setAvatarPreview] = useState(null);

  // Avatar crop modal state
  const [showAvatarModal, setShowAvatarModal] = useState(false);
  const [avatarSource, setAvatarSource] = useState(null);
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [croppedAreaPixels, setCroppedAreaPixels] = useState(null);
  const [savingAvatar, setSavingAvatar] = useState(false);

  // Two-factor auth state (shared with header's security score)
  const [twoFactorEnabled, setTwoFactorEnabled] = useState(false);

  // Get user initials for avatar
  const userInitials = useMemo(() => {
    if (user?.full_name) {
      const names = user.full_name.split(" ");
      return names.length > 1
        ? `${names[0][0]}${names[names.length - 1][0]}`.toUpperCase()
        : names[0].substring(0, 2).toUpperCase();
    }
    return user?.username?.substring(0, 2).toUpperCase() || "U";
  }, [user]);

  // Profile completion percentage
  const profileCompletion = useMemo(() => {
    const fields = [
      user?.full_name,
      user?.organization,
      user?.phone,
      user?.is_email_verified,
      twoFactorEnabled,
      user?.avatar_url || avatarPreview,
    ];
    const filled = fields.filter(Boolean).length;
    return Math.round((filled / fields.length) * 100);
  }, [user, twoFactorEnabled, avatarPreview]);

  // Reset form when user changes
  useEffect(() => {
    if (user) {
      if (typeof user.two_factor_enabled === "boolean") {
        setTwoFactorEnabled(user.two_factor_enabled);
      }
    }
  }, [user]);

  // Prevent background scrolling when modal is open
  useEffect(() => {
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = "unset";
    };
  }, []);

  // Handle close with animation
  const handleClose = () => {
    setIsClosing(true);
    setTimeout(() => {
      onClose();
    }, 300);
  };

  // ===== PROFILE HANDLERS =====
  const [formData, setFormData] = useState({
    full_name: user?.full_name || "",
    organization: user?.organization || "",
    department: user?.department || "",
    phone: user?.phone || "",
    timezone: user?.timezone || "UTC",
  });

  useEffect(() => {
    if (user) {
      setFormData({
        full_name: user.full_name || "",
        organization: user.organization || "",
        department: user.department || "",
        phone: user.phone || "",
        timezone: user.timezone || "UTC",
      });
    }
  }, [user]);

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleSaveProfile = async () => {
    setIsUpdating(true);
    try {
      await updateProfile(formData);
      setIsEditing(false);
    } catch (error) {
      // Error is handled by updateProfile in AuthContext
    } finally {
      setIsUpdating(false);
    }
  };

  const handleCancel = () => {
    setFormData({
      full_name: user?.full_name || "",
      organization: user?.organization || "",
      department: user?.department || "",
      phone: user?.phone || "",
      timezone: user?.timezone || "UTC",
    });
    setIsEditing(false);
  };

  const handleResendVerification = async () => {
    try {
      const response = await resendVerificationEmail(user?.email);
      toast.success(response?.message || "Verification email sent! Check your inbox.");
    } catch (error) {
      toast.error(
        error?.response?.data?.detail || "Failed to send verification email. Please try again."
      );
    }
  };

  // ===== AVATAR HANDLERS =====
  const createCroppedImage = useCallback(async (imageSrc, pixelCrop) => {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.crossOrigin = "anonymous";
      image.onload = () => {
        const canvas = document.createElement("canvas");
        const ctx = canvas.getContext("2d");
        const outputSize = 400;
        canvas.width = outputSize;
        canvas.height = outputSize;
        ctx.drawImage(
          image,
          pixelCrop.x,
          pixelCrop.y,
          pixelCrop.width,
          pixelCrop.height,
          0,
          0,
          outputSize,
          outputSize
        );
        const base64 = canvas.toDataURL("image/jpeg", 0.92);
        resolve(base64);
      };
      image.onerror = () => reject(new Error("Failed to load image"));
      image.src = imageSrc;
    });
  }, []);

  const handleAvatarSelect = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      if (file.size > 10 * 1024 * 1024) {
        toast.error("Image must be less than 10MB");
        return;
      }
      if (!file.type.startsWith("image/")) {
        toast.error("Please select an image file");
        return;
      }
      const reader = new FileReader();
      reader.onloadend = () => {
        setAvatarSource(reader.result);
        setShowAvatarModal(true);
        setCrop({ x: 0, y: 0 });
        setZoom(1);
      };
      reader.readAsDataURL(file);
    }
    e.target.value = "";
  };

  const onCropComplete = useCallback((croppedArea, croppedAreaPixels) => {
    setCroppedAreaPixels(croppedAreaPixels);
  }, []);

  const handleSaveAvatar = async () => {
    if (!avatarSource || !croppedAreaPixels) return;
    try {
      setSavingAvatar(true);
      const croppedImage = await createCroppedImage(avatarSource, croppedAreaPixels);
      await authAPI.updateAvatar(croppedImage);
      setAvatarPreview(croppedImage);
      setShowAvatarModal(false);
      setAvatarSource(null);
      toast.success("Avatar updated successfully!");
      if (refreshUserProfile) refreshUserProfile();
    } catch (error) {
      toast.error("Failed to save avatar");
    } finally {
      setSavingAvatar(false);
    }
  };

  const handleRemoveAvatar = async () => {
    try {
      setSavingAvatar(true);
      await authAPI.updateAvatar("");
      setAvatarPreview(null);
      setShowAvatarModal(false);
      setAvatarSource(null);
      toast.success("Avatar removed");
      if (refreshUserProfile) refreshUserProfile();
    } catch (error) {
      toast.error("Failed to remove avatar");
    } finally {
      setSavingAvatar(false);
    }
  };

  const handleCancelAvatarEdit = () => {
    setShowAvatarModal(false);
    setAvatarSource(null);
    setCrop({ x: 0, y: 0 });
    setZoom(1);
  };

  const handleAvatarClick = () => {
    setAvatarSource(null);
    setShowAvatarModal(true);
    setCrop({ x: 0, y: 0 });
    setZoom(1);
  };

  const handleLogout = () => {
    logout();
    handleClose();
  };

  // ===== UTILITY FUNCTIONS =====
  const formatDate = (dateString) => {
    if (!dateString) return "N/A";
    const date = new Date(dateString.endsWith("Z") ? dateString : dateString + "Z");
    return date.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
  };

  const formatDateTime = (dateString) => {
    if (!dateString) return "Never";
    const date = new Date(dateString.endsWith("Z") ? dateString : dateString + "Z");
    return date.toLocaleString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const copyToClipboard = useCallback((text) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    toast.success("Copied to clipboard!");
    setTimeout(() => setCopied(false), 2000);
  }, []);

  const timezones = [
    "UTC",
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Los_Angeles",
    "Europe/London",
    "Europe/Paris",
    "Europe/Berlin",
    "Asia/Tokyo",
    "Asia/Shanghai",
    "Asia/Kolkata",
    "Australia/Sydney",
  ];

  // ===== SECURITY SCORE =====
  const securityScore = useMemo(() => {
    let score = 0;
    const factors = [];
    if (user?.is_email_verified) {
      score += 25;
      factors.push({ name: "Email Verified", completed: true });
    } else {
      factors.push({ name: "Email Verified", completed: false });
    }
    if (user?.phone) {
      score += 15;
      factors.push({ name: "Phone Added", completed: true });
    } else {
      factors.push({ name: "Phone Added", completed: false });
    }
    if (twoFactorEnabled) {
      score += 30;
      factors.push({ name: "2FA Enabled", completed: true });
    } else {
      factors.push({ name: "2FA Enabled", completed: false });
    }
    if (user?.organization) {
      score += 10;
      factors.push({ name: "Organization Set", completed: true });
    } else {
      factors.push({ name: "Organization Set", completed: false });
    }
    score += 20;
    factors.push({ name: "Strong Password", completed: true });
    return { score, factors };
  }, [user, twoFactorEnabled]);

  const getSecurityScoreColor = (score) => {
    if (score >= 80) return { text: "text-emerald-400", bg: "bg-emerald-400" };
    if (score >= 60) return { text: "text-brass-300", bg: "bg-brass-400" };
    if (score >= 40) return { text: "text-amber-300", bg: "bg-amber-400" };
    return { text: "text-red-300", bg: "bg-red-400" };
  };

  const tabs = [
    { key: "profile", label: "Profile", icon: UserCircleIcon },
    { key: "account", label: "Account", icon: IdentificationIcon },
    { key: "security", label: "Security", icon: ShieldCheckIcon },
    { key: "notifications", label: "Alerts", icon: BellIcon },
  ];

  const hasAvatar = Boolean(avatarPreview || user?.avatar_url);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-0 sm:p-4">
      <AnimatePresence>
        {!isClosing && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="absolute inset-0 bg-black/80"
            onClick={handleClose}
          />
        )}
      </AnimatePresence>

      {/* Modal */}
      <AnimatePresence>
        {!isClosing && (
          <motion.div
            key="modal"
            role="dialog"
            aria-modal="true"
            aria-label="Profile settings"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            className="relative flex h-full max-h-[100dvh] w-full max-w-3xl flex-col overflow-hidden border border-gray-800/90 bg-[#0e1011] shadow-raised sm:h-auto sm:max-h-[92vh] sm:rounded-panel"
          >
            {/* Header */}
            <div className="border-b border-gray-800/80 px-5 pt-5 sm:px-6 sm:pt-6">
              <div className="flex items-start justify-between gap-4">
                <div className="flex min-w-0 items-center gap-4">
                  {/* Avatar */}
                  <div className="relative shrink-0">
                    <button
                      type="button"
                      onClick={handleAvatarClick}
                      aria-label="Change avatar"
                      className="group relative flex h-16 w-16 items-center justify-center overflow-hidden rounded-onyx border border-gray-700 bg-[#141517] sm:h-20 sm:w-20"
                    >
                      {hasAvatar ? (
                        <img
                          src={avatarPreview || user?.avatar_url}
                          alt="Avatar"
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <span className="font-display text-2xl leading-none text-brass-200">
                          {userInitials}
                        </span>
                      )}
                      <span className="absolute inset-0 flex items-center justify-center bg-black/65 opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                        {hasAvatar ? (
                          <PencilIcon className="h-5 w-5 text-white" />
                        ) : (
                          <CameraIcon className="h-5 w-5 text-white" />
                        )}
                      </span>
                    </button>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept="image/*"
                      onChange={handleAvatarSelect}
                      className="hidden"
                    />
                    {user?.is_email_verified && (
                      <span className="absolute -bottom-1 -right-1 flex h-5 w-5 items-center justify-center rounded-full border border-emerald-900/60 bg-[#0e1011]">
                        <CheckIcon className="h-3 w-3 text-emerald-400" />
                      </span>
                    )}
                  </div>

                  <div className="min-w-0">
                    <p className="eyebrow text-gray-500">Account</p>
                    <div className="mt-1 flex flex-wrap items-center gap-2">
                      <h2 className="truncate font-display text-2xl leading-none tracking-tight text-white sm:text-3xl">
                        {user?.full_name || user?.username || "User"}
                      </h2>
                      {user?.role === "admin" && (
                        <span className="rounded-full border border-brass-500/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.12em] text-brass-300">
                          Admin
                        </span>
                      )}
                    </div>
                    <div className="mt-2 flex items-center gap-1.5">
                      <span className="truncate font-mono text-[11px] text-gray-500">
                        @{user?.username}
                      </span>
                      <button
                        onClick={() => copyToClipboard(user?.username)}
                        aria-label="Copy username"
                        className="rounded-sm p-1 text-gray-600 transition-colors hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                        title="Copy username"
                      >
                        <DocumentDuplicateIcon
                          className={`h-3 w-3 ${copied ? "text-emerald-400" : ""}`}
                        />
                      </button>
                    </div>
                    <div className="mt-3 flex items-center gap-3">
                      <div className="h-1 w-24 overflow-hidden rounded-full bg-gray-800 sm:w-32">
                        <div
                          className="h-full rounded-full bg-brass-500 transition-all duration-500"
                          style={{ width: `${profileCompletion}%` }}
                        />
                      </div>
                      <span className="font-mono text-[10px] text-gray-500">
                        {profileCompletion}% complete
                      </span>
                    </div>
                  </div>
                </div>

                <button
                  onClick={handleClose}
                  aria-label="Close profile"
                  className="rounded-sm p-2 text-gray-500 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
                >
                  <XMarkIcon className="h-5 w-5" />
                </button>
              </div>

              {/* Tabs */}
              <div
                role="tablist"
                aria-label="Profile sections"
                className="mt-4 flex gap-1 overflow-x-auto"
              >
                {tabs.map((tab) => (
                  <button
                    key={tab.key}
                    role="tab"
                    aria-selected={activeTab === tab.key}
                    aria-label={tab.label}
                    onClick={() => setActiveTab(tab.key)}
                    className={`relative flex flex-1 items-center justify-center gap-2 whitespace-nowrap border-b-2 px-3 py-3 text-[10px] font-medium uppercase tracking-[0.1em] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 ${
                      activeTab === tab.key
                        ? "border-brass-400 text-brass-200"
                        : "border-transparent text-gray-500 hover:text-gray-300"
                    }`}
                  >
                    <tab.icon className="h-3.5 w-3.5" aria-hidden="true" />
                    <span className="hidden sm:inline">{tab.label}</span>
                    {tab.key === "security" && securityScore.score < 80 && (
                      <span className="h-1.5 w-1.5 rounded-full bg-amber-400" aria-hidden="true" />
                    )}
                  </button>
                ))}
              </div>
            </div>

            {/* Content */}
            <div role="tabpanel" className="flex-1 overflow-y-auto px-5 py-5 sm:px-6 sm:py-6">
              <AnimatePresence mode="wait">
                <motion.div
                  key={activeTab}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.18 }}
                >
                  {/* Profile Tab */}
                  {activeTab === "profile" && (
                    <ProfileInfo
                      user={user}
                      securityScore={securityScore}
                      getSecurityScoreColor={getSecurityScoreColor}
                      isEditing={isEditing}
                      formData={formData}
                      handleInputChange={handleInputChange}
                      isUpdating={isUpdating}
                      handleSaveProfile={handleSaveProfile}
                      handleCancel={handleCancel}
                      setIsEditing={setIsEditing}
                      formatDate={formatDate}
                      timezones={timezones}
                    />
                  )}

                  {/* Account Tab */}
                  {activeTab === "account" && (
                    <AccountInfo
                      user={user}
                      handleResendVerification={handleResendVerification}
                      formatDate={formatDate}
                      formatDateTime={formatDateTime}
                    />
                  )}

                  {/* Security Tab */}
                  {activeTab === "security" && (
                    <SecuritySettings
                      securityScore={securityScore}
                      getSecurityScoreColor={getSecurityScoreColor}
                      onLogout={handleLogout}
                    />
                  )}

                  {/* Notifications Tab */}
                  {activeTab === "notifications" && <NotificationPreferences />}
                </motion.div>
              </AnimatePresence>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <AvatarCropModal
        showAvatarModal={showAvatarModal}
        avatarSource={avatarSource}
        crop={crop}
        zoom={zoom}
        croppedAreaPixels={croppedAreaPixels}
        savingAvatar={savingAvatar}
        avatarPreview={avatarPreview}
        user={user}
        fileInputRef={fileInputRef}
        handleCancelAvatarEdit={handleCancelAvatarEdit}
        handleSaveAvatar={handleSaveAvatar}
        handleRemoveAvatar={handleRemoveAvatar}
        onCropComplete={onCropComplete}
        setCrop={setCrop}
        setZoom={setZoom}
        handleAvatarSelect={handleAvatarSelect}
      />
    </div>
  );
};
