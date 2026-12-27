import heroPoster from "../../../assets/marketing/aperture/hero-poster.webp";
import signalStill from "../../../assets/marketing/aperture/signal.webp";
import scanStill from "../../../assets/marketing/aperture/scan.webp";
import evidenceStill from "../../../assets/marketing/aperture/evidence.webp";
import gateStill from "../../../assets/marketing/aperture/gate.webp";

export const APERTURE_STILLS = {
  hero: {
    src: heroPoster,
    alt: "Illustrative ONYX aperture lens open over a dark evidence plane, with the brass calibration ring and three severity nodes.",
  },
  signal: {
    src: signalStill,
    alt: "Illustrative aperture lens closed to a narrow opening in the Signal state.",
  },
  scan: {
    src: scanStill,
    alt: "Illustrative aperture lens opening across scanner rows in the Scan state.",
  },
  evidence: {
    src: evidenceStill,
    alt: "Illustrative aperture lens fully open over code lines and severity nodes in the Evidence state.",
  },
  gate: {
    src: gateStill,
    alt: "Illustrative aperture lens stopped down with a sealed brass ring in the Gate state.",
  },
};

const ApertureStill = ({ stage = "hero", alt, priority = false, className = "" }) => {
  const still = APERTURE_STILLS[stage] ?? APERTURE_STILLS.hero;
  // React 18 does not map the camelCase fetchPriority prop; spread the
  // lowercase HTML attribute so the browser gets the priority hint without a
  // development warning.
  const priorityAttribute = priority ? { fetchpriority: "high" } : {};
  return (
    <img
      {...priorityAttribute}
      src={still.src}
      alt={alt ?? still.alt}
      width={1200}
      height={1200}
      loading={priority ? "eager" : "lazy"}
      decoding={priority ? "sync" : "async"}
      draggable={false}
      className={`h-full w-full object-cover ${className}`}
    />
  );
};

export default ApertureStill;
