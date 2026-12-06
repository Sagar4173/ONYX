import { motion } from "framer-motion";

const HealthScoreRing = ({ score }) => {
  const radius = 60;
  const stroke = 8;
  const normalizedRadius = radius - stroke * 2;
  const circumference = normalizedRadius * 2 * Math.PI;
  const strokeDashoffset = circumference - (score / 100) * circumference;

  const getColor = () => {
    if (score >= 80) return { stroke: "#5daf78", text: "text-green-400" };
    if (score >= 60) return { stroke: "#d3a747", text: "text-brass-300" };
    return { stroke: "#d06f66", text: "text-red-300" };
  };

  const colors = getColor();

  return (
    <div className="relative inline-flex items-center justify-center">
      <svg height={radius * 2} width={radius * 2} className="transform -rotate-90">
        <circle
          stroke="#2a2b2d"
          fill="transparent"
          strokeWidth={stroke}
          r={normalizedRadius}
          cx={radius}
          cy={radius}
        />
        <motion.circle
          stroke={colors.stroke}
          fill="transparent"
          strokeWidth={stroke}
          strokeDasharray={`${circumference} ${circumference}`}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset }}
          transition={{ duration: 0.8, ease: "easeOut" }}
          strokeLinecap="round"
          r={normalizedRadius}
          cx={radius}
          cy={radius}
        />
      </svg>
      <div className="absolute flex flex-col items-center justify-center">
        <span className={`font-display text-3xl leading-none ${colors.text}`}>{score}</span>
        <span className="mt-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
          Health
        </span>
      </div>
    </div>
  );
};

export default HealthScoreRing;
