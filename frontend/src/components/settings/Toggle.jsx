import { motion } from "framer-motion";

const Toggle = ({ enabled, onChange, disabled = false, label }) => (
  <button
    role="switch"
    aria-checked={enabled}
    aria-label={label}
    onClick={() => !disabled && onChange(!enabled)}
    disabled={disabled}
    className={`relative inline-flex h-5 w-9 items-center rounded-full border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011] ${
      enabled ? "border-brass-400 bg-brass-400" : "border-gray-700 bg-gray-800/70"
    } ${disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer"}`}
  >
    <motion.span
      layout
      transition={{ type: "spring", stiffness: 500, damping: 30 }}
      className={`inline-block h-3.5 w-3.5 rounded-full ${
        enabled ? "translate-x-[18px] bg-gray-950" : "translate-x-1 bg-gray-500"
      }`}
    />
  </button>
);

export default Toggle;
