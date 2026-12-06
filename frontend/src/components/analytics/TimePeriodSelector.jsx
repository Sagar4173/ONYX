import { motion } from "framer-motion";

const periods = [
  { value: 7, label: "7 Days" },
  { value: 30, label: "30 Days" },
  { value: 90, label: "90 Days" },
];

const TimePeriodSelector = ({ value, onChange }) => (
  <div className="flex items-center gap-1 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-1">
    {periods.map((period) => (
      <button
        key={period.value}
        onClick={() => onChange(period.value)}
        className={`relative rounded-onyx px-3 py-1.5 text-xs font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
          value === period.value ? "text-brass-200" : "text-gray-500 hover:text-gray-200"
        }`}
      >
        {value === period.value && (
          <motion.span
            layoutId="period-indicator"
            className="absolute inset-0 rounded-onyx border border-brass-500/25 bg-brass-500/[0.07]"
            initial={false}
            transition={{ type: "spring", stiffness: 400, damping: 30 }}
          />
        )}
        <span className="relative z-10">{period.label}</span>
      </button>
    ))}
  </div>
);

export default TimePeriodSelector;
