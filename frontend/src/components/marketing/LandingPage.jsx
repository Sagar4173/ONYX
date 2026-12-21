import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { mapLegacyHash } from "./landingContent";
import { scrollToLandingSection } from "./scrollToLandingSection";
import LandingNavbar from "./sections/LandingNavbar";
import LandingHero from "./sections/LandingHero";
import EvidenceFlowSection from "./sections/EvidenceFlowSection";
import ProductProofSection from "./sections/ProductProofSection";
import FieldManualSection from "./sections/FieldManualSection";
import CoverageSection from "./sections/CoverageSection";
import PricingSection from "./sections/PricingSection";
import ClosingCtaSection from "./sections/ClosingCtaSection";
import LandingFooter from "./sections/LandingFooter";

const KNOWN_ANCHORS = new Set([
  "top",
  "lens",
  "product",
  "field-manual",
  "coverage",
  "pricing",
  "start",
]);

const LandingPage = () => {
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(
    () => () => {
      document.documentElement.classList.remove("onyx-landing-revealed");
    },
    []
  );

  useEffect(() => {
    const raw = location.hash.replace(/^#/, "");
    if (!raw) return undefined;

    const mapped = mapLegacyHash(raw);
    if (mapped) {
      navigate(
        { pathname: location.pathname, search: location.search, hash: `#${mapped}` },
        { replace: true }
      );
      return undefined;
    }

    if (!KNOWN_ANCHORS.has(raw)) return undefined;

    let cancelled = false;
    let frame = 0;
    const schedule = () => {
      frame = requestAnimationFrame(() => {
        if (!cancelled) scrollToLandingSection(raw);
      });
    };
    const fonts = document.fonts;
    if (fonts?.status === "loading" && typeof fonts.ready?.then === "function") {
      fonts.ready.then(() => {
        if (!cancelled) schedule();
      });
    } else {
      schedule();
    }
    return () => {
      cancelled = true;
      if (frame) cancelAnimationFrame(frame);
    };
  }, [location.hash, location.pathname, location.search, navigate]);

  return (
    <div className="min-h-screen overflow-x-clip bg-[var(--onyx-canvas)] text-[var(--onyx-bone)]">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <LandingNavbar />
      <main id="main-content" tabIndex={-1}>
        <LandingHero />
        <EvidenceFlowSection />
        <ProductProofSection />
        <FieldManualSection />
        <CoverageSection />
        <PricingSection id="pricing" />
        <ClosingCtaSection />
      </main>
      <LandingFooter />
    </div>
  );
};

export default LandingPage;
