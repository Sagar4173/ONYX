const REVEAL_CLASS = "onyx-landing-revealed";

export function scrollToLandingSection(id) {
  if (typeof document === "undefined") return false;
  const target = document.getElementById(id);
  if (!target) return false;

  // Below-the-fold bands use content-visibility: auto. Render them before
  // measuring so a smooth scroll cannot chase a target that moves as deferred
  // sections resolve their real heights.
  document.documentElement.classList.add(REVEAL_CLASS);
  void document.documentElement.offsetHeight;

  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  target.scrollIntoView({
    behavior: reduced ? "auto" : "smooth",
    block: "start",
  });
  return true;
}
