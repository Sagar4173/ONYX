/**
 * ONYX mark — a faceted ring cut from stone.
 *
 * The silhouette is an octagonal ring; a single cut on the upper-right edge
 * carries the brass inlay. The ring is drawn in currentColor so it reads on
 * obsidian and bone surfaces; the facet keeps its brass. At small sizes the
 * single-facet "mini" cut replaces the split facet so the mark stays clean.
 */
const FACETS = {
  brass: {
    light: "#e0c06d",
    dark: "#a37128",
    seam: "rgba(138, 100, 35, 0.8)",
    edge: "#e0c06d",
    mini: "#d3a747",
  },
  deep: {
    light: "#8a6423",
    dark: "#4a3a1a",
    seam: "rgba(11, 12, 13, 0.55)",
    edge: "#8a6423",
    mini: "#8a6423",
  },
};

const OnyxLogo = ({ className = "w-10 h-10", variant = "default", facet = "brass" }) => {
  const tones = FACETS[facet] ?? FACETS.brass;
  const mini = variant === "mini";

  return (
    <svg
      viewBox="8 8 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      {/* Octagonal ring, cut to the edge of the viewBox so 1em = the visible mark */}
      <path
        d="M32 8 L49 15 L56 32 L49 49 L32 56 L15 49 L8 32 L15 15 Z M32 14.5 A17.5 17.5 0 1 0 32 49.5 A17.5 17.5 0 1 0 32 14.5 Z"
        fill="currentColor"
        fillRule="evenodd"
      />

      {mini ? (
        <path d="M49 15 L56 32 L49.5 32 A17.5 17.5 0 0 0 44.37 19.63 Z" fill={tones.mini} />
      ) : (
        <>
          {/* Split brass crown: light and shadow faces of the same cut */}
          <path
            d="M49 15 L52.5 23.5 L46.9 25.8 A17.5 17.5 0 0 0 44.37 19.63 Z"
            fill={tones.light}
          />
          <path d="M52.5 23.5 L56 32 L49.5 32 A17.5 17.5 0 0 0 46.9 25.8 Z" fill={tones.dark} />
          <path d="M52.5 23.5 L46.9 25.8" stroke={tones.seam} strokeWidth="0.55" opacity="0.8" />
        </>
      )}

      <path d="M49 15 L56 32" stroke={tones.edge} strokeWidth="0.8" />
    </svg>
  );
};

export default OnyxLogo;
