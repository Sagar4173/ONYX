import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { ArrowRightIcon, ArrowDownIcon } from "@heroicons/react/24/outline";
import { AnimatedCounter } from "../../../components/ui/StyleComponents";
import TypeWriter from "../TypeWriter";
import { complianceFrameworks, scanners } from "../landingPageData";

const HeroSection = ({ counters, scrollToSection, heroRef, securityMetrics, heroWords }) => {
  const navigate = useNavigate();

  return (
    <section
      ref={heroRef}
      className="relative flex min-h-screen items-center justify-center overflow-hidden pt-20"
    >
      <div className="mx-auto w-full max-w-7xl px-6 py-24">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
          className="mb-10 flex items-center gap-4"
        >
          <span className="h-px w-10 bg-brass-500/60" aria-hidden="true" />
          <span className="eyebrow text-brass-400/90">Security intelligence</span>
          <span className="hidden font-mono text-[10px] uppercase tracking-[0.14em] text-gray-600 sm:block">
            Evidence over noise
          </span>
        </motion.div>

        <motion.h1
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.08 }}
          className="max-w-5xl font-display text-[3.6rem] leading-[0.95] tracking-tight text-white sm:text-[5rem] lg:text-[6.6rem]"
        >
          Stop
          <span className="block text-brass-400">
            <TypeWriter words={heroWords} />
          </span>
          <span className="block">before they start.</span>
        </motion.h1>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.2 }}
          className="mt-10 grid gap-8 lg:grid-cols-[1.1fr_0.9fr] lg:items-end"
        >
          <p className="max-w-2xl text-base leading-relaxed text-gray-400 sm:text-lg">
            ONYX scans, triages, and explains your codebase with {scanners.length} scanner
            integrations, a changed-files-only PR gate, and optional AI-assisted analysis — so every
            finding reaches your team with the evidence to act on it.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row lg:justify-end">
            <button
              onClick={() => navigate("/register")}
              className="group inline-flex items-center justify-center gap-2.5 rounded-onyx bg-white px-6 py-3 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-950"
            >
              Create account
              <ArrowRightIcon
                className="h-4 w-4 transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </button>
            <button
              onClick={() => scrollToSection("features")}
              className="inline-flex items-center justify-center gap-2 rounded-onyx border border-gray-700 px-6 py-3 text-sm font-medium text-gray-300 transition-colors hover:border-brass-500/40 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
            >
              See how it works
            </button>
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.32 }}
          className="mt-16 grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-gray-800/80 bg-gray-800/60 sm:grid-cols-4"
        >
          {securityMetrics.map((stat) => {
            const value = counters[stat.key];
            const hasValue = value !== null && value !== undefined && value > 0;
            return (
              <div key={stat.label} className="bg-[#0f1112] p-5 sm:p-6">
                <p className="font-display text-3xl leading-none tracking-tight text-white sm:text-4xl">
                  {hasValue ? (
                    <AnimatedCounter
                      value={value}
                      suffix={stat.key === "uptime" ? "%" : ""}
                      decimals={stat.key === "uptime" ? 1 : 0}
                      duration={1800}
                    />
                  ) : (
                    <span className="text-gray-700">—</span>
                  )}
                </p>
                <p className="mt-3 font-mono text-[9px] uppercase tracking-eyebrow text-gray-500">
                  {stat.label}
                </p>
              </div>
            );
          })}
        </motion.div>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.5, delay: 0.5 }}
          className="mt-10 flex flex-wrap items-center gap-x-7 gap-y-3 font-mono text-[10px] uppercase tracking-[0.12em] text-gray-600"
        >
          <span>{scanners.length} scanner integrations</span>
          <span className="h-3 w-px bg-gray-800" aria-hidden="true" />
          <span>{complianceFrameworks.length} framework mappings</span>
          <span className="h-3 w-px bg-gray-800" aria-hidden="true" />
          <span>AI provider failover</span>
        </motion.div>
      </div>

      <button
        type="button"
        onClick={() => scrollToSection("features")}
        className="absolute bottom-7 left-1/2 flex -translate-x-1/2 flex-col items-center gap-2 text-gray-600 transition-colors hover:text-gray-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        aria-label="Scroll to features"
      >
        <span className="font-mono text-[9px] uppercase tracking-[0.2em]">Explore</span>
        <ArrowDownIcon className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
    </section>
  );
};

export default HeroSection;
