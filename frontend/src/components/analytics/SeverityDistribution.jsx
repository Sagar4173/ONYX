import { motion } from "framer-motion";

const severities = [
  {
    key: "critical",
    label: "Critical",
    bar: "bg-red-500",
    text: "text-red-300",
    dot: "bg-red-400",
  },
  {
    key: "high",
    label: "High",
    bar: "bg-orange-500",
    text: "text-orange-300",
    dot: "bg-orange-400",
  },
  {
    key: "medium",
    label: "Medium",
    bar: "bg-brass-500",
    text: "text-brass-300",
    dot: "bg-brass-400",
  },
  {
    key: "low",
    label: "Low",
    bar: "bg-blue-500",
    text: "text-blue-300",
    dot: "bg-blue-400",
  },
  {
    key: "info",
    label: "Info",
    bar: "bg-gray-600",
    text: "text-gray-400",
    dot: "bg-gray-500",
  },
];

const SeverityDistribution = ({ data }) => {
  const total = severities.reduce((sum, s) => sum + (data?.[s.key] || 0), 0) || 1;

  return (
    <div className="space-y-4">
      {severities.map((severity) => {
        const count = data?.[severity.key] || 0;
        const pct = Math.round((count / total) * 100);
        return (
          <div key={severity.key}>
            <div className="mb-2 flex items-center justify-between">
              <span className={`flex items-center gap-2 text-xs font-medium ${severity.text}`}>
                <span className={`h-1.5 w-1.5 rounded-full ${severity.dot}`} />
                {severity.label}
              </span>
              <span className="font-mono text-xs text-gray-500">
                {count} ({pct}%)
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-gray-800">
              <motion.div
                className={`h-full rounded-full ${severity.bar}`}
                initial={{ width: 0 }}
                animate={{ width: `${pct}%` }}
                transition={{ duration: 0.8, ease: "easeOut" }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
};

export default SeverityDistribution;
