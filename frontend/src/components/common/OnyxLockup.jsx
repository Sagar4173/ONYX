/**
 * ONYX lockup — the faceted ring set as the O of the wordmark.
 *
 * The ring is sized to the cap height of Instrument Serif (0.72em), so the
 * lockup stays aligned at any size. Pass a number for a fixed size or any CSS
 * length string for responsive layouts. The tagline is optional.
 */
import OnyxLogo from "./OnyxLogo";

const OnyxLockup = ({
  size = 72,
  tagline = "Security Intelligence",
  variant,
  facet = "brass",
  className = "",
  taglineClassName = "text-gray-500",
}) => {
  const fontSize = typeof size === "number" ? `${size}px` : size;
  const markVariant = variant ?? (typeof size === "number" && size <= 24 ? "mini" : "default");
  const label = tagline ? `ONYX — ${tagline}` : "ONYX";

  return (
    <span
      role="img"
      aria-label={label}
      className={`inline-flex flex-col ${className}`}
      style={{ fontSize, "--lockup-size": fontSize }}
    >
      <span aria-hidden="true" className="flex items-center">
        <OnyxLogo
          variant={markVariant}
          facet={facet}
          className="mr-[0.055em] h-[0.72em] w-[0.72em] flex-none"
        />
        <span className="font-display leading-[0.8]" style={{ letterSpacing: "0.005em" }}>
          NYX
        </span>
      </span>
      {tagline ? (
        <span
          aria-hidden="true"
          className={`font-mono uppercase tracking-[0.27em] ${taglineClassName}`}
          style={{
            fontSize: "max(7px, calc(var(--lockup-size) * 0.125))",
            marginTop: "max(6px, calc(var(--lockup-size) * 0.14))",
          }}
        >
          {tagline}
        </span>
      ) : null}
    </span>
  );
};

export default OnyxLockup;
