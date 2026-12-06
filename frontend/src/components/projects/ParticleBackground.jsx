/**
 * ParticleBackground — legacy name retained for compatibility.
 *
 * The old animated cyan/violet particle field is gone. Interior pages that have
 * not been individually redesigned now inherit a static, almost subliminal
 * obsidian wash instead, so no surface drifts outside the brand.
 */
const ParticleBackground = () => (
  <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden" aria-hidden="true">
    <div
      className="absolute inset-x-0 top-0 h-[420px]"
      style={{
        backgroundImage:
          "radial-gradient(ellipse 60% 100% at 50% 0%, rgba(211,167,71,0.035), transparent 70%)",
      }}
    />
  </div>
);

export default ParticleBackground;
