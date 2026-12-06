import { motion } from "framer-motion";
import {
  UserCircleIcon,
  EnvelopeIcon,
  BuildingOfficeIcon,
  CheckBadgeIcon,
  PencilIcon,
  XMarkIcon,
  PhoneIcon,
  GlobeAltIcon,
  ShieldCheckIcon,
  ClockIcon,
  CalendarIcon,
  ArrowPathIcon,
  ChevronRightIcon,
  InformationCircleIcon,
  CheckCircleIcon,
  CommandLineIcon,
} from "@heroicons/react/24/outline";

const staggerVariants = {
  hidden: { opacity: 0, y: 8 },
  visible: (i) => ({
    opacity: 1,
    y: 0,
    transition: { delay: i * 0.04, duration: 0.2 },
  }),
};

const inputClass =
  "w-full rounded-onyx border border-gray-700 bg-[#0b0c0d] px-3 py-2 text-sm text-white placeholder-gray-600 transition-colors focus:border-brass-500 focus:outline-none focus:ring-1 focus:ring-brass-500/30";

const FieldCard = ({ icon: Icon, label, trailing, children }) => (
  <div className="rounded-onyx border border-gray-800 bg-[#111214] p-4">
    <div className="flex items-center gap-2">
      <Icon className="h-3.5 w-3.5 text-brass-300/80" aria-hidden="true" />
      <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
        {label}
      </span>
      {trailing}
    </div>
    <div className="mt-3">{children}</div>
  </div>
);

const valueClass = "text-sm font-medium text-gray-100";

export const ProfileInfo = ({
  user,
  securityScore,
  getSecurityScoreColor,
  isEditing,
  formData,
  handleInputChange,
  isUpdating,
  handleSaveProfile,
  handleCancel,
  setIsEditing,
  formatDate,
  timezones,
}) => {
  const scoreTone = getSecurityScoreColor(securityScore.score);

  return (
    <motion.div
      initial="hidden"
      animate="visible"
      className="space-y-4"
      variants={{ visible: { transition: { staggerChildren: 0.03 } } }}
    >
      <motion.div custom={0} variants={staggerVariants}>
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-5">
          <div className="flex flex-wrap items-center justify-between gap-5">
            <div className="flex items-center gap-4">
              <div className="relative">
                <svg viewBox="0 0 80 80" className="h-20 w-20 -rotate-90">
                  <circle
                    cx="40"
                    cy="40"
                    r="34"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="5"
                    className="text-gray-800"
                  />
                  <circle
                    cx="40"
                    cy="40"
                    r="34"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="5"
                    strokeLinecap="round"
                    strokeDasharray={`${(securityScore.score / 100) * 213.63} 213.63`}
                    className={`${scoreTone.text} transition-all duration-700 ease-out`}
                  />
                </svg>
                <div className="absolute inset-0 flex items-center justify-center">
                  <span className="data-num text-xl text-white">{securityScore.score}</span>
                </div>
              </div>
              <div>
                <p className="eyebrow text-gray-500">Security posture</p>
                <h3 className="mt-1 font-display text-xl leading-none tracking-tight text-white">
                  Account security
                </h3>
                <p className="mt-1.5 text-xs text-gray-500">
                  {securityScore.score >= 80
                    ? "Excellent protection"
                    : securityScore.score >= 60
                      ? "Good, with room to improve"
                      : "Needs attention"}
                </p>
              </div>
            </div>

            <div className="hidden max-w-xs flex-wrap gap-1.5 md:flex">
              {securityScore.factors.map((factor, i) => (
                <span
                  key={i}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-1 font-mono text-[9px] uppercase tracking-[0.08em] ${
                    factor.completed
                      ? "border-emerald-900/50 text-emerald-300/90"
                      : "border-gray-800 text-gray-600"
                  }`}
                >
                  <span
                    className={`h-1 w-1 rounded-full ${factor.completed ? "bg-emerald-400" : "bg-gray-700"}`}
                    aria-hidden="true"
                  />
                  {factor.name}
                </span>
              ))}
            </div>
          </div>
        </div>
      </motion.div>

      <motion.div custom={1} variants={staggerVariants}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {[
            {
              label: "Member since",
              value: formatDate(user?.created_at) || "N/A",
              icon: CalendarIcon,
            },
            {
              label: "Account role",
              value: user?.role || "User",
              icon: ShieldCheckIcon,
            },
            {
              label: "Email status",
              value: user?.is_email_verified ? "Verified" : "Pending",
              icon: CheckBadgeIcon,
            },
          ].map((stat) => (
            <div
              key={stat.label}
              className="rounded-onyx border border-gray-800 bg-[#111214] px-4 py-3.5"
            >
              <div className="flex items-center gap-2">
                <stat.icon className="h-3.5 w-3.5 text-gray-500" aria-hidden="true" />
                <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                  {stat.label}
                </span>
              </div>
              <p className="mt-2 text-[13px] font-medium capitalize leading-snug text-gray-100">
                {stat.value}
              </p>
            </div>
          ))}
        </div>
      </motion.div>

      <motion.div custom={2} variants={staggerVariants}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <FieldCard
            icon={UserCircleIcon}
            label="Username"
            trailing={
              <span className="ml-auto rounded-full border border-gray-800 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.12em] text-gray-600">
                Read-only
              </span>
            }
          >
            <p className="font-mono text-sm text-gray-200">@{user?.username}</p>
          </FieldCard>

          <FieldCard
            icon={EnvelopeIcon}
            label="Email"
            trailing={
              user?.is_email_verified ? (
                <span className="ml-auto inline-flex items-center gap-1 rounded-full border border-emerald-900/50 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-emerald-300">
                  <CheckBadgeIcon className="h-3 w-3" aria-hidden="true" />
                  Verified
                </span>
              ) : (
                <span className="ml-auto inline-flex items-center gap-1 rounded-full border border-amber-900/50 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-amber-300">
                  <ClockIcon className="h-3 w-3" aria-hidden="true" />
                  Pending
                </span>
              )
            }
          >
            <p className={`${valueClass} truncate`}>{user?.email}</p>
          </FieldCard>
        </div>
      </motion.div>

      <motion.div custom={3} variants={staggerVariants}>
        <div className="space-y-3">
          <FieldCard
            icon={UserCircleIcon}
            label="Full name"
            trailing={
              isEditing && (
                <span className="ml-auto font-mono text-[9px] uppercase tracking-[0.12em] text-brass-300">
                  Editing
                </span>
              )
            }
          >
            {isEditing ? (
              <input
                type="text"
                name="full_name"
                value={formData.full_name}
                onChange={handleInputChange}
                className={inputClass}
                placeholder="Enter your full name"
              />
            ) : (
              <p className={valueClass}>
                {user?.full_name || (
                  <span className="inline-flex items-center gap-1.5 text-xs font-normal italic text-gray-600">
                    <InformationCircleIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    Not provided
                  </span>
                )}
              </p>
            )}
          </FieldCard>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <FieldCard icon={BuildingOfficeIcon} label="Organization">
              {isEditing ? (
                <input
                  type="text"
                  name="organization"
                  value={formData.organization}
                  onChange={handleInputChange}
                  className={inputClass}
                  placeholder="Your organization"
                />
              ) : (
                <p className={valueClass}>
                  {user?.organization || (
                    <span className="text-xs font-normal italic text-gray-600">Not provided</span>
                  )}
                </p>
              )}
            </FieldCard>

            <FieldCard icon={CommandLineIcon} label="Department">
              {isEditing ? (
                <input
                  type="text"
                  name="department"
                  value={formData.department}
                  onChange={handleInputChange}
                  className={inputClass}
                  placeholder="Your department"
                />
              ) : (
                <p className={valueClass}>
                  {user?.department || (
                    <span className="text-xs font-normal italic text-gray-600">Not provided</span>
                  )}
                </p>
              )}
            </FieldCard>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <FieldCard
              icon={PhoneIcon}
              label="Phone"
              trailing={
                !user?.phone &&
                !isEditing && (
                  <span className="ml-auto rounded-full border border-amber-900/50 px-2 py-0.5 font-mono text-[8px] uppercase tracking-[0.1em] text-amber-300">
                    +15 security
                  </span>
                )
              }
            >
              {isEditing ? (
                <input
                  type="tel"
                  name="phone"
                  value={formData.phone}
                  onChange={handleInputChange}
                  className={inputClass}
                  placeholder="+1 (555) 000-0000"
                />
              ) : (
                <p className={valueClass}>
                  {user?.phone || (
                    <span className="text-xs font-normal italic text-gray-600">Not provided</span>
                  )}
                </p>
              )}
            </FieldCard>

            <FieldCard icon={GlobeAltIcon} label="Timezone">
              {isEditing ? (
                <div className="relative">
                  <select
                    name="timezone"
                    value={formData.timezone}
                    onChange={handleInputChange}
                    className={`${inputClass} cursor-pointer appearance-none pr-9`}
                  >
                    {timezones.map((tz) => (
                      <option key={tz} value={tz} className="bg-gray-900">
                        {tz.replace(/_/g, " ")}
                      </option>
                    ))}
                  </select>
                  <ChevronRightIcon
                    className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 rotate-90 text-gray-500"
                    aria-hidden="true"
                  />
                </div>
              ) : (
                <p className={valueClass}>{(user?.timezone || "UTC").replace(/_/g, " ")}</p>
              )}
            </FieldCard>
          </div>
        </div>
      </motion.div>

      <motion.div custom={4} variants={staggerVariants}>
        <div className="pt-2">
          {isEditing ? (
            <div className="flex gap-2.5">
              <button
                onClick={handleSaveProfile}
                disabled={isUpdating}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-onyx bg-brass-500 px-5 py-3 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isUpdating ? (
                  <>
                    <ArrowPathIcon className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Saving...
                  </>
                ) : (
                  <>
                    <CheckCircleIcon className="h-4 w-4" aria-hidden="true" />
                    Save changes
                  </>
                )}
              </button>
              <button
                onClick={handleCancel}
                disabled={isUpdating}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-onyx border border-gray-700 px-5 py-3 text-[13px] font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <XMarkIcon className="h-4 w-4" aria-hidden="true" />
                Cancel
              </button>
            </div>
          ) : (
            <button
              onClick={() => setIsEditing(true)}
              className="inline-flex w-full items-center justify-center gap-2 rounded-onyx bg-brass-500 px-5 py-3 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
            >
              <PencilIcon className="h-4 w-4" aria-hidden="true" />
              Edit profile
              <ChevronRightIcon className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>
      </motion.div>
    </motion.div>
  );
};
