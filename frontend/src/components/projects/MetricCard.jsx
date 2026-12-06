import { useEffect } from "react";
import { useSpring, useTransform, motion } from "framer-motion";

const LEGACY_TONES = {
  "#06b6d4": "#d3a747",
  "#22d3ee": "#d3a747",
  "#0891b2": "#c08d33",
  "#a78bfa": "#ac8562",
  "#8b5cf6": "#ac8562",
  "#7c3aed": "#916a49",
  "#22c55e": "#5daf78",
  "#10b981": "#5daf78",
  "#ef4444": "#d06f66",
  "#f59e0b": "#d3a747",
  "#eab308": "#d3a747",
  "#3b82f6": "#719fb4",
};

const resolveTone = (color, colorClass = "") => {
  if (colorClass) {
    if (/(red|rose)/.test(colorClass)) return "#d06f66";
    if (/(emerald|green)/.test(colorClass)) return "#5daf78";
    if (/(blue|sky)/.test(colorClass)) return "#719fb4";
    return "#d3a747";
  }
  return LEGACY_TONES[color] || color || "#d3a747";
};

const Sparkline = ({ data = [], color }) => {
  if (data.length < 2) return null;
  const w = 88;
  const h = 24;
  const max = Math.max(...data, 1);
  const min = Math.min(...data, 0);
  const range = max - min || 1;
  const points = data
    .map((v, i) => `${(i / (data.length - 1)) * w},${h - ((v - min) / range) * h}`)
    .join(" ");
  return (
    <svg
      width={w}
      height={h}
      viewBox={`0 0 ${w} ${h}`}
      className="flex-shrink-0"
      aria-hidden="true"
    >
      <polyline
        points={points}
        fill="none"
        stroke={color}
        strokeOpacity="0.7"
        strokeWidth="1.25"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
};

/**
 * MetricCard — a single measured reading.
 *
 * Supports both the legacy `label` + `color` props (used across interior pages)
 * and the dashboard's `title` + `colorClass` shape.
 */
const MetricCard = ({
  icon: Icon,
  label,
  title,
  value = 0,
  trend,
  color = "#d3a747",
  colorClass = "",
  formatter = (v) => v,
}) => {
  const accent = resolveTone(color, colorClass);
  const isNumeric = typeof value === "number" && Number.isFinite(value);

  const springValue = useSpring(isNumeric ? value : 0, {
    damping: 26,
    stiffness: 120,
    mass: 0.6,
  });
  const displayValue = useTransform(springValue, (v) => formatter(Math.round(v)));

  useEffect(() => {
    if (isNumeric) springValue.set(value);
  }, [isNumeric, springValue, value]);

  return (
    <div className="onyx-card group flex flex-col justify-between p-5 transition-colors hover:border-gray-700">
      <div className="mb-4 flex items-center justify-between gap-3">
        {Icon && (
          <span
            className="flex h-8 w-8 items-center justify-center rounded-onyx border"
            style={{ borderColor: `${accent}33`, backgroundColor: `${accent}14` }}
          >
            <Icon className="h-4 w-4" style={{ color: accent }} aria-hidden="true" />
          </span>
        )}
        {Array.isArray(trend) && trend.length >= 2 && <Sparkline data={trend} color={accent} />}
      </div>

      <div>
        {isNumeric ? (
          <motion.p className="font-display text-[2.5rem] leading-none tracking-tight text-white">
            {displayValue}
          </motion.p>
        ) : (
          <p className="font-display text-2xl leading-none tracking-tight text-white">{value}</p>
        )}
        <p className="mt-2 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
          {label || title || "Metric"}
        </p>
      </div>
    </div>
  );
};

export default MetricCard;
