const REVEAL_CLASS = "onyx-landing-revealed";
let scrollRequest = 0;

export function scrollToLandingSection(id) {
  if (typeof document === "undefined") return false;
  const target = document.getElementById(id);
  if (!target) return false;

  // Below-the-fold bands use content-visibility: auto. Render them before
  // measuring so a smooth scroll cannot chase a target that moves as deferred
  // sections resolve their real heights.
  document.documentElement.classList.add(REVEAL_CLASS);
  void document.documentElement.offsetHeight;

  const request = ++scrollRequest;
  const scroll = () => {
    if (request !== scrollRequest || !target.isConnected) return;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
    target.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };
  // Revealing bands can request fonts that change their heights. Measure the
  // scroll destination only once those fonts have finished loading.
  if (document.fonts?.status === "loading") {
    document.fonts.ready.then(scroll);
  } else {
    scroll();
  }
  return true;
}
