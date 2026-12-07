import { motion } from "framer-motion";
import { useState, useEffect, useRef, useCallback } from "react";
import FixSuggestionModal from "./FixSuggestionModal";
import { securityMetrics, scanners } from "./landingPageData";
import LandingNavbar from "./sections/LandingNavbar";
import HeroSection from "./sections/HeroSection";
import ComplianceSection from "./sections/ComplianceSection";
import FeaturesSection from "./sections/FeaturesSection";
import ScannersSection from "./sections/ScannersSection";
import IntegrationsSection from "./sections/IntegrationsSection";
import WhyOnyxSection from "./sections/WhyOnyxSection";
import PricingSection from "./sections/PricingSection";
import CTASection from "./sections/CTASection";
import LandingFooter from "./sections/LandingFooter";

const DEFAULT_COUNTERS = { scans: 0, vulnerabilities: 0, developers: 0, uptime: null };

const LandingPage = () => {
  const [activeFeature, setActiveFeature] = useState(0);
  const [scrollY, setScrollY] = useState(0);
  const [counters, setCounters] = useState(DEFAULT_COUNTERS);
  const [currentTestimonial, setCurrentTestimonial] = useState(0);
  const [isNavOpen, setIsNavOpen] = useState(false);
  const [activeTab, setActiveTab] = useState("all");
  const [showFixModal, setShowFixModal] = useState(null);
  const heroRef = useRef(null);

  const heroWords = ["Vulnerabilities", "Threats", "Breaches", "Attacks", "Risks"];

  const scrollToSection = useCallback((sectionId) => {
    const el = document.getElementById(sectionId);
    if (el) el.scrollIntoView({ behavior: "smooth" });
    setIsNavOpen(false);
  }, []);

  useEffect(() => {
    const handleScroll = () => setScrollY(window.scrollY);
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const fetchStats = async () => {
      try {
        const res = await fetch("/api/stats/public");
        if (!res.ok) throw new Error("Failed");
        const data = await res.json();
        if (!cancelled) {
          setCounters({
            scans: data.total_scans || 0,
            vulnerabilities: data.total_vulnerabilities || 0,
            developers: data.total_developers || 0,
            uptime: data.uptime != null ? data.uptime : null,
          });
        }
      } catch {
        if (!cancelled) setCounters(DEFAULT_COUNTERS);
      }
    };
    fetchStats();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const timer = setInterval(() => {
      setActiveFeature((prev) => (prev + 1) % 6);
    }, 5000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTestimonial((prev) => (prev + 1) % 3);
    }, 6000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="min-h-screen overflow-x-hidden bg-gray-950 text-white">
      {showFixModal && (
        <FixSuggestionModal type={showFixModal} onClose={() => setShowFixModal(null)} />
      )}

      <LandingNavbar
        scrollY={scrollY}
        isNavOpen={isNavOpen}
        setIsNavOpen={setIsNavOpen}
        scrollToSection={scrollToSection}
      />

      <HeroSection
        counters={counters}
        scrollToSection={scrollToSection}
        heroRef={heroRef}
        securityMetrics={securityMetrics}
        heroWords={heroWords}
      />

      <ComplianceSection />

      <motion.section
        initial={{ opacity: 0 }}
        whileInView={{ opacity: 1 }}
        viewport={{ once: true, margin: "-80px" }}
        transition={{ duration: 0.4 }}
        className="border-b border-gray-800/80 py-24"
      >
        <div className="mx-auto max-w-7xl px-6">
          <div className="mb-14 max-w-2xl">
            <p className="eyebrow mb-4 text-brass-400/90">Quick setup</p>
            <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
              Secure in minutes.
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-gray-400 md:text-base">
              Connect a repository and the first evidence-backed scan begins without a lengthy
              onboarding project.
            </p>
          </div>

          <div className="grid gap-px overflow-hidden rounded-panel border border-gray-800/80 bg-gray-800/60 md:grid-cols-4">
            {[
              { step: "01", title: "Connect", desc: "Link a repository with read-only access." },
              {
                step: "02",
                title: "Scan",
                desc: `${scanners.length} scanners and dual AI review inspect the code.`,
              },
              { step: "03", title: "Fix", desc: "Get a precise location and remediation path." },
              {
                step: "04",
                title: "Protect",
                desc: "Keep monitoring, evidence, and history in one place.",
              },
            ].map((item) => (
              <div key={item.title} className="bg-[#0f1112] p-6">
                <span className="font-mono text-[10px] tracking-[0.14em] text-brass-500">
                  {item.step}
                </span>
                <h3 className="mt-6 text-[15px] font-medium text-white">{item.title}</h3>
                <p className="mt-2 text-xs leading-relaxed text-gray-500">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </motion.section>

      <FeaturesSection
        id="features"
        activeFeature={activeFeature}
        setActiveFeature={setActiveFeature}
        setShowFixModal={setShowFixModal}
      />

      <ScannersSection activeTab={activeTab} setActiveTab={setActiveTab} />

      <IntegrationsSection id="integrations" />

      <WhyOnyxSection
        id="why-onyx"
        currentTestimonial={currentTestimonial}
        setCurrentTestimonial={setCurrentTestimonial}
      />

      <PricingSection id="pricing" />

      <CTASection id="contact" />

      <LandingFooter />
    </div>
  );
};

export default LandingPage;
