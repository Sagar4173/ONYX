import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { mapLegacyHash } from "./landingContent";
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

    const frame = requestAnimationFrame(() => {
      const target = document.getElementById(raw);
      if (!target) return;
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      target.scrollIntoView({
        behavior: reduced ? "auto" : "smooth",
        block: "start",
      });
    });
    return () => cancelAnimationFrame(frame);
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
