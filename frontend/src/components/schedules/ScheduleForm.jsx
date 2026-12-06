import { useState } from "react";
import { motion } from "framer-motion";
import { XMarkIcon } from "@heroicons/react/24/outline";

const CRON_PRESETS = [
  { label: "Every hour", value: "0 * * * *" },
  { label: "Every 6 hours", value: "0 */6 * * *" },
  { label: "Every 12 hours", value: "0 */12 * * *" },
  { label: "Daily at midnight", value: "0 0 * * *" },
  { label: "Daily at 2 AM", value: "0 2 * * *" },
  { label: "Weekly on Sunday midnight", value: "0 0 * * 0" },
  { label: "Monthly on 1st at midnight", value: "0 0 1 * *" },
  { label: "Custom", value: "custom" },
];

const SCAN_TYPE_OPTIONS = [
  { value: "sast", label: "SAST", desc: "Static analysis" },
  { value: "dast", label: "DAST", desc: "Dynamic analysis" },
  { value: "sca", label: "SCA", desc: "Dependency check" },
  { value: "secrets", label: "Secrets", desc: "Secret detection" },
  { value: "iac", label: "IaC", desc: "Infrastructure as Code" },
  { value: "container", label: "Container", desc: "Container scan" },
  { value: "comprehensive", label: "Comprehensive", desc: "All scanners" },
];

const TIMEZONES = [
  "UTC",
  "US/Eastern",
  "US/Central",
  "US/Mountain",
  "US/Pacific",
  "Europe/London",
  "Europe/Berlin",
  "Europe/Paris",
  "Asia/Tokyo",
  "Asia/Shanghai",
  "Asia/Kolkata",
  "Australia/Sydney",
];

const CRON_FIELD_RE = /^[A-Za-z0-9*/,-]+$/;

const isValidCron = (expression) => {
  if (typeof expression !== "string") return false;
  const fields = expression.trim().split(/\s+/);
  return fields.length === 5 && fields.every((f) => CRON_FIELD_RE.test(f));
};

const INPUT_CLASS =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-white placeholder-gray-600 transition-colors focus:border-brass-400/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/30";

const OPTION_ACTIVE = "border-brass-500/40 bg-brass-500/[0.08] text-brass-200";
const OPTION_IDLE =
  "border-gray-800 bg-[#0b0c0d] text-gray-400 hover:border-gray-700 hover:text-gray-200";

const ScheduleForm = ({ initial, onSubmit, onCancel }) => {
  const [cronPreset, setCronPreset] = useState(
    initial?.cron_expression && CRON_PRESETS.some((p) => p.value === initial.cron_expression)
      ? initial.cron_expression
      : "custom"
  );
  const [customCron, setCustomCron] = useState(
    initial?.cron_expression && !CRON_PRESETS.some((p) => p.value === initial.cron_expression)
      ? initial.cron_expression
      : "0 2 * * *"
  );
  const [name, setName] = useState(initial?.name || "");
  const [description, setDescription] = useState(initial?.description || "");
  const [target, setTarget] = useState(initial?.target || "");
  const [scanTypes, setScanTypes] = useState(initial?.scan_types || ["sast", "secrets"]);
  const [timezone, setTimezone] = useState(initial?.timezone || "UTC");
  const [submitting, setSubmitting] = useState(false);
  const [cronError, setCronError] = useState("");

  const isEditing = !!initial;

  const handleSubmit = async (e) => {
    e.preventDefault();
    const cronExpression = cronPreset === "custom" ? customCron.trim() : cronPreset;
    if (!name.trim() || !target.trim()) return;
    if (scanTypes.length === 0) return;
    if (!isValidCron(cronExpression)) {
      setCronError(
        "Invalid cron expression — use 5 fields: minute hour day-of-month month day-of-week"
      );
      return;
    }
    setCronError("");

    setSubmitting(true);
    try {
      await onSubmit({
        name: name.trim(),
        description: description.trim() || null,
        target: target.trim(),
        scan_types: scanTypes,
        cron_expression: cronExpression,
        timezone,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const toggleScanType = (val) => {
    if (val === "comprehensive") {
      setScanTypes(["comprehensive"]);
      return;
    }
    let updated;
    if (scanTypes.includes(val)) {
      updated = scanTypes.filter((s) => s !== val && s !== "comprehensive");
    } else {
      updated = [...scanTypes.filter((s) => s !== "comprehensive"), val];
    }
    setScanTypes(updated.length > 0 ? updated : ["sast"]);
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
    >
      <motion.div
        initial={{ scale: 0.97, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        className="relative w-full max-w-lg rounded-panel border border-gray-800/80 bg-[#0e1011] shadow-panel"
      >
        <div className="flex items-center justify-between border-b border-gray-800/70 p-5">
          <h2 className="font-display text-lg tracking-wide text-white">
            {isEditing ? "Edit Schedule" : "New Schedule"}
          </h2>
          <button
            onClick={onCancel}
            className="rounded-onyx p-1.5 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
          >
            <XMarkIcon className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="max-h-[70vh] space-y-4 overflow-y-auto p-5">
          <div>
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Daily Security Scan"
              className={INPUT_CLASS}
              required
            />
          </div>

          <div>
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Description
            </label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional description"
              className={INPUT_CLASS}
            />
          </div>

          <div>
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Target Repository URL
            </label>
            <input
              type="text"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              placeholder="https://github.com/org/repo.git"
              className={`${INPUT_CLASS} font-mono`}
              required
            />
          </div>

          <div>
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Scan Types
            </label>
            <div className="grid grid-cols-2 gap-1.5">
              {SCAN_TYPE_OPTIONS.map((opt) => {
                const active = scanTypes.includes(opt.value);
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => toggleScanType(opt.value)}
                    className={`rounded-onyx border px-3 py-2 text-left text-xs transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                      active ? OPTION_ACTIVE : OPTION_IDLE
                    }`}
                  >
                    <div className="font-medium">{opt.label}</div>
                    <div className="text-[10px] opacity-70">{opt.desc}</div>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Schedule (Cron)
            </label>
            <div className="mb-2 grid grid-cols-2 gap-1.5">
              {CRON_PRESETS.map((preset) => {
                const active = cronPreset === preset.value;
                return (
                  <button
                    key={preset.value}
                    type="button"
                    onClick={() => setCronPreset(preset.value)}
                    className={`rounded-onyx border px-3 py-2 text-xs transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                      active ? OPTION_ACTIVE : OPTION_IDLE
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
            {cronPreset === "custom" && (
              <div>
                <input
                  type="text"
                  value={customCron}
                  onChange={(e) => {
                    setCustomCron(e.target.value);
                    if (cronError) setCronError("");
                  }}
                  placeholder="min hour dom mon dow"
                  className={`${INPUT_CLASS} font-mono`}
                />
                <p className="mt-1 text-[10px] text-gray-600">
                  Format: minute hour day-of-month month day-of-week
                </p>
              </div>
            )}
            {cronError && <p className="mt-1.5 text-xs text-red-400">{cronError}</p>}
          </div>

          <div>
            <label className="mb-1.5 block font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Timezone
            </label>
            <select
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className={`${INPUT_CLASS} [&>option]:bg-[#0b0c0d] [&>option]:text-white`}
            >
              {TIMEZONES.map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-3 pt-2">
            <button
              type="submit"
              disabled={submitting || !name.trim() || !target.trim() || scanTypes.length === 0}
              className="flex-1 rounded-onyx bg-brass-400 py-2.5 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
            >
              {submitting ? "Saving..." : isEditing ? "Update Schedule" : "Create Schedule"}
            </button>
            <button
              type="button"
              onClick={onCancel}
              className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-5 py-2.5 text-sm font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
            >
              Cancel
            </button>
          </div>
        </form>
      </motion.div>
    </motion.div>
  );
};

export default ScheduleForm;
