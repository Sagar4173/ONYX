import { motion } from "framer-motion";
import { AnimatedCounter } from "../ui/StyleComponents";

/**
 * DashboardHero — the organization's posture read as a single editorial figure.
 *
 * A large serif score, a flat brass gauge, and one line of interpretation.
 * No globe, particles, or glow: the number is the ornament.
 */
const DashboardHero = ({ securityScore, scoreTrend }) => {
  const score = securityScore == null ? null : Math.round(securityScore);

  const phase = (() => {
    if (score == null) return { label: "Awaiting data", tone: "text-gray-500" };
    if (score >= 85) return { label: "Strong posture", tone: "text-emerald-400" };
    if (score >= 70) return { label: "Stable posture", tone: "text-brass-300" };
    if (score >= 50) return { label: "Watch posture", tone: "text-amber-300" };
    return { label: "At risk", tone: "text-red-400" };
  })();

  const trendLabel =
    scoreTrend == null
      ? null
      : scoreTrend > 0
        ? `+${Math.abs(scoreTrend)}% over the last period`
        : scoreTrend < 0
          ? `−${Math.abs(scoreTrend)}% over the last period`
          : "Unchanged over the last period";

  const filledTicks = score == null ? 0 : Math.round((score / 100) * 24);

  return (
    <motion.section
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="onyx-card mb-6 overflow-hidden"
      aria-label="Organization security posture"
    >
      <div className="grid lg:grid-cols-[1.15fr_0.85fr]">
        <div className="relative p-6 sm:p-8">
          <p className="eyebrow mb-5">Organization posture</p>

          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <span className="font-display text-[5.5rem] leading-[0.82] tracking-tight text-white sm:text-[7rem]">
              {score != null ? <AnimatedCounter value={score} /> : "—"}
            </span>
            <span className="font-mono text-[11px] uppercase tracking-eyebrow text-gray-600">
              / 100
            </span>
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2">
            <span className={`text-[13px] font-medium ${phase.tone}`}>{phase.label}</span>
            {trendLabel && (
              <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-gray-500">
                <span
                  className={
                    scoreTrend > 0
                      ? "text-emerald-400"
                      : scoreTrend < 0
                        ? "text-red-400"
                        : "text-gray-500"
                  }
                >
                  {scoreTrend > 0 ? "▲" : scoreTrend < 0 ? "▼" : "—"}
                </span>
                {trendLabel}
              </span>
            )}
          </div>

          <p className="mt-5 max-w-md text-xs leading-relaxed text-gray-500">
            A weighted read of your latest completed scans. The score rises when critical and high
            findings are resolved and verified.
          </p>
        </div>

        <div className="relative border-t border-gray-800/80 p-6 sm:p-8 lg:border-l lg:border-t-0">
          <div className="flex items-center justify-between">
            <p className="eyebrow">Posture scale</p>
            <p className="font-mono text-[10px] text-gray-600">
              {new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </p>
          </div>

          <div className="mt-6 flex h-16 items-end gap-[3px]" aria-hidden="true">
            {Array.from({ length: 24 }).map((_, i) => (
              <span
                key={i}
                className={`flex-1 rounded-[1px] transition-colors ${
                  i < filledTicks ? (i < 12 ? "bg-brass-600/70" : "bg-brass-400") : "bg-gray-800"
                }`}
                style={{ height: `${28 + ((i * 7) % 73)}%` }}
              />
            ))}
          </div>

          <div className="mt-5 grid grid-cols-2 gap-4 border-t border-gray-800/70 pt-5">
            <div>
              <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                Readings
              </p>
              <p className="mt-1 data-num text-sm text-gray-200">
                {score != null ? "Live" : "Pending"}
              </p>
            </div>
            <div>
              <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
                Confidence
              </p>
              <p className="mt-1 data-num text-sm text-gray-200">
                {score != null && score >= 70 ? "High" : score != null ? "Moderate" : "—"}
              </p>
            </div>
          </div>
        </div>
      </div>
    </motion.section>
  );
};

export default DashboardHero;
