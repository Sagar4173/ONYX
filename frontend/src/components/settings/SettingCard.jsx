import { motion } from "framer-motion";

const accentBorders = {
  warning: "border-l-brass-400",
  danger: "border-l-red-500/80",
};

const SettingCard = ({ title, description, children, type = "default" }) => (
  <motion.div
    initial={{ opacity: 0, y: 10 }}
    whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true }}
    transition={{ duration: 0.3 }}
    className={`rounded-panel border border-l-4 border-gray-800/80 bg-[#0e1011] p-5 sm:p-6 ${
      accentBorders[type] || "border-l-gray-800"
    }`}
  >
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 flex-1">
        <h4 className="text-sm font-medium tracking-tight text-white">{title}</h4>
        {description && <p className="mt-1 text-xs leading-relaxed text-gray-500">{description}</p>}
      </div>
      <div className="ml-2 flex-shrink-0">{children}</div>
    </div>
  </motion.div>
);

export default SettingCard;
