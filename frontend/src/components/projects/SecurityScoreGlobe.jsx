const TONES = {
  strong: "#5daf78",
  fair: "#d3a747",
  weak: "#d06f66",
};

const clamp = (value) => Math.max(0, Math.min(100, Number(value) || 0));

/**
 * SecurityScoreGlobe — a static instrument dial.
 *
 * The old rotating wireframe and orbiting particles are gone; the score is now
 * read as a single engraved ring, which keeps attention on the number itself.
 */
const SecurityScoreGlobe = ({ score = null, isScanActive = false, size = 140, className = "" }) => {
  const hasScore = score !== null && score !== undefined;
  const value = hasScore ? clamp(score) : 0;
  const tone = hasScore
    ? value >= 80
      ? TONES.strong
      : value >= 60
        ? TONES.fair
        : TONES.weak
    : "#74716a";
  const stroke = 2;
  const radius = size / 2 - 10;
  const circumference = 2 * Math.PI * radius;
  const dash = (value / 100) * circumference;

  return (
    <div
      className={`relative ${className}`}
      style={{ width: size, height: size }}
      role="img"
      aria-label={
        hasScore ? `Security score ${Math.round(value)} out of 100` : "Security score unavailable"
      }
    >
      <svg width={size} height={size} className="block" aria-hidden="true">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(244, 241, 234, 0.07)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={tone}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${dash} ${circumference}`}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius - 8}
          fill="none"
          stroke="rgba(244, 241, 234, 0.045)"
          strokeWidth="1"
        />
        {[0, 90, 180, 270].map((angle) => {
          const radians = (angle * Math.PI) / 180;
          const outer = radius + 4;
          const inner = radius - 1;
          return (
            <line
              key={angle}
              x1={size / 2 + Math.cos(radians) * inner}
              y1={size / 2 + Math.sin(radians) * inner}
              x2={size / 2 + Math.cos(radians) * outer}
              y2={size / 2 + Math.sin(radians) * outer}
              stroke="rgba(244, 241, 234, 0.18)"
              strokeWidth="1"
            />
          );
        })}
      </svg>

      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-[2.4rem] leading-none tracking-tight text-white">
          {hasScore ? Math.round(value) : "—"}
        </span>
        <span className="mt-1 font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
          / 100
        </span>
        {isScanActive && (
          <span className="mt-1.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-400">
            Live
          </span>
        )}
      </div>
    </div>
  );
};

export default SecurityScoreGlobe;
