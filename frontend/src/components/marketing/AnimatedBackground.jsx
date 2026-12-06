/**
 * AnimatedBackground — legacy name retained for compatibility.
 * Static stone wash; the moving mesh and glow blobs are no longer part of ONYX.
 */
const AnimatedBackground = () => (
  <div className="pointer-events-none fixed inset-0 overflow-hidden" aria-hidden="true">
    <div
      className="absolute inset-x-0 top-0 h-[520px]"
      style={{
        backgroundImage:
          "radial-gradient(ellipse 70% 100% at 30% 0%, rgba(211,167,71,0.05), transparent 70%)",
      }}
    />
    <div
      className="absolute inset-0 opacity-[0.02]"
      style={{
        backgroundImage:
          "linear-gradient(rgba(244,241,234,0.12) 1px, transparent 1px), linear-gradient(90deg, rgba(244,241,234,0.12) 1px, transparent 1px)",
        backgroundSize: "120px 120px",
      }}
    />
  </div>
);

export default AnimatedBackground;
