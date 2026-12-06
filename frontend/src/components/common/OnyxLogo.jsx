/**
 * ONYX mark — a cut onyx stone rendered as a flat, faceted gem.
 *
 * The mark is intentionally typographic rather than illustrative: a hexagonal
 * silhouette split by three facet lines, with a single brass-lit face. It stays
 * legible down to 16px and looks at home beside the Instrument Serif wordmark.
 */
const OnyxLogo = ({ className = "w-10 h-10", variant = "default" }) => {
  const litFace = variant === "glow" ? 0.22 : 0.16;

  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      {/* Brass-lit top-right face */}
      <path d="M16 2.75 27.25 9.25 16 14.75Z" fill={`rgba(211, 167, 71, ${litFace})`} />
      {/* Lower faces, barely lifted from the black */}
      <path d="M16 14.75 27.25 22.75 16 29.25Z" fill="rgba(244, 241, 234, 0.035)" />
      <path d="M16 14.75 4.75 22.75 16 29.25Z" fill="rgba(244, 241, 234, 0.015)" />

      {/* Gem silhouette */}
      <path
        d="M16 2.75 27.25 9.25V22.75L16 29.25 4.75 22.75V9.25Z"
        stroke="#d3a747"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />

      {/* Facet grid */}
      <path
        d="M16 2.75V14.75M4.75 9.25 16 14.75 27.25 9.25M4.75 22.75 16 14.75 27.25 22.75M16 14.75V29.25"
        stroke="rgba(244, 241, 234, 0.38)"
        strokeWidth={variant === "mini" ? 0.6 : 0.7}
        strokeLinejoin="round"
      />

      {variant !== "mini" && (
        <path
          d="M16 14.75 20.5 12.15 16 9.55 11.5 12.15Z"
          stroke="rgba(211, 167, 71, 0.55)"
          strokeWidth="0.5"
          strokeLinejoin="round"
        />
      )}
    </svg>
  );
};

export default OnyxLogo;
