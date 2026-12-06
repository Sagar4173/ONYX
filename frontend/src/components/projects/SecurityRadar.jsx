const DEFAULT_AXES = [
  { label: "SAST", value: 0 },
  { label: "Secrets", value: 0 },
  { label: "Dependencies", value: 0 },
  { label: "Container", value: 0 },
  { label: "IaC", value: 0 },
  { label: "DAST", value: 0 },
];

const clamp = (value) => Math.max(0, Math.min(100, Number(value) || 0));

/**
 * SecurityRadar — static coverage plot.
 *
 * The legacy animation loop and sweep gradient are intentionally removed. The
 * engraved rings read as an instrument panel rather than a sci-fi HUD.
 */
const SecurityRadar = ({ data = DEFAULT_AXES, size = 280, className = "" }) => {
  const center = size / 2;
  const radius = size * 0.36;
  const axes = data.length > 0 ? data : DEFAULT_AXES;
  const angleStep = (2 * Math.PI) / axes.length;

  const pointAt = (index, ratio) => {
    const angle = -Math.PI / 2 + index * angleStep;
    return {
      x: center + radius * ratio * Math.cos(angle),
      y: center + radius * ratio * Math.sin(angle),
    };
  };

  const polygon = axes
    .map((axis, index) => {
      const point = pointAt(index, clamp(axis.value) / 100);
      return `${point.x},${point.y}`;
    })
    .join(" ");

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      className={className}
      role="img"
      aria-label="Scanner coverage radar"
    >
      {[0.25, 0.5, 0.75, 1].map((ratio) => (
        <polygon
          key={ratio}
          points={axes
            .map((_, index) => {
              const point = pointAt(index, ratio);
              return `${point.x},${point.y}`;
            })
            .join(" ")}
          fill="none"
          stroke="rgba(244, 241, 234, 0.07)"
          strokeWidth="1"
        />
      ))}

      {axes.map((axis, index) => {
        const point = pointAt(index, 1);
        return (
          <line
            key={axis.label}
            x1={center}
            y1={center}
            x2={point.x}
            y2={point.y}
            stroke="rgba(244, 241, 234, 0.06)"
            strokeWidth="1"
          />
        );
      })}

      <polygon
        points={polygon}
        fill="rgba(211, 167, 71, 0.12)"
        stroke="#d3a747"
        strokeWidth="1.5"
      />

      {axes.map((axis, index) => {
        const value = clamp(axis.value);
        const point = pointAt(index, value / 100);
        return (
          <circle
            key={`${axis.label}-dot`}
            cx={point.x}
            cy={point.y}
            r={value > 0 ? 3 : 2}
            fill={value > 0 ? "#e0c06d" : "rgba(244, 241, 234, 0.2)"}
          />
        );
      })}

      {axes.map((axis, index) => {
        const angle = -Math.PI / 2 + index * angleStep;
        const labelRadius = radius + 22;
        const x = center + labelRadius * Math.cos(angle);
        const y = center + labelRadius * Math.sin(angle);
        const anchor = Math.abs(Math.cos(angle)) < 0.2 ? "middle" : x > center ? "start" : "end";
        return (
          <g key={`${axis.label}-label`}>
            <text
              x={x}
              y={y - 3}
              textAnchor={anchor}
              fill="#a8a59c"
              fontSize="10"
              fontFamily="'JetBrains Mono Variable', ui-monospace, monospace"
              letterSpacing="0.08em"
            >
              {axis.label.toUpperCase()}
            </text>
            <text
              x={x}
              y={y + 10}
              textAnchor={anchor}
              fill="#74716a"
              fontSize="10"
              fontFamily="'JetBrains Mono Variable', ui-monospace, monospace"
            >
              {Math.round(clamp(axis.value))}%
            </text>
          </g>
        );
      })}
    </svg>
  );
};

export default SecurityRadar;
