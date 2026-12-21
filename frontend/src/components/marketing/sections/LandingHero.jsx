import { Link } from "react-router-dom";
import { ArrowDownIcon, ArrowRightIcon } from "@heroicons/react/24/outline";
import { HERO_COMMAND, heroFacts } from "../landingContent";
import { CopyButton, InstrumentFrame } from "../primitives";
import ApertureStill from "../aperture/ApertureStill";

const LandingHero = () => {
  const scrollToFieldManual = () => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    document.getElementById("field-manual")?.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };

  return (
    <section
      id="top"
      aria-labelledby="landing-hero-title"
      className="relative border-b border-[var(--onyx-line)] pt-28 pb-16 md:pt-36"
    >
      <div className="mx-auto max-w-[1320px] px-6">
        <div className="grid gap-14 lg:grid-cols-[1.1fr_0.9fr] lg:items-center">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
              ONYX / Security intelligence
            </p>
            <h1
              id="landing-hero-title"
              className="mt-6 max-w-[11ch] font-display text-[clamp(3.25rem,7.5vw,7.25rem)] leading-[0.92] tracking-tight text-[var(--onyx-bone)]"
            >
              Nothing ships <em className="text-[var(--onyx-brass)]">unseen</em>.
            </h1>
            <p className="mt-7 max-w-[58ch] text-base leading-relaxed text-[var(--onyx-fog)] md:text-lg">
              ONYX scans your source, proves every finding with its evidence, and gates the pull
              request before it merges.
            </p>

            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link
                to="/register"
                className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-onyx bg-[var(--onyx-bone)] px-5 text-sm font-semibold text-[var(--onyx-canvas)] transition-colors hover:bg-white"
              >
                Create account
                <ArrowRightIcon aria-hidden="true" className="h-4 w-4" />
              </Link>
              <button
                type="button"
                onClick={scrollToFieldManual}
                className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] px-5 text-sm font-medium text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
              >
                Run ONYX locally
              </button>
            </div>

            <div className="mt-8 max-w-xl rounded-panel border border-[var(--onyx-line-strong)] bg-[var(--onyx-surface)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <code className="font-mono text-[12px] text-[var(--onyx-bone)]">
                  {HERO_COMMAND}
                </code>
                <CopyButton text={HERO_COMMAND} label="hero scan command" />
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--onyx-line)] pt-3">
                <p className="text-xs text-[var(--onyx-fog)]">From backend/ · no API token</p>
                <button
                  type="button"
                  onClick={scrollToFieldManual}
                  className="inline-flex min-h-[44px] items-center gap-2 text-xs font-medium text-[var(--onyx-brass)]"
                >
                  How it runs <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <ul className="mt-9 grid grid-cols-2 gap-px overflow-hidden border-y border-[var(--onyx-line)] bg-[var(--onyx-line)] sm:grid-cols-4">
              {heroFacts.map((fact) => (
                <li
                  key={fact}
                  className="bg-[var(--onyx-canvas)] px-3 py-4 font-mono text-[10px] uppercase leading-relaxed tracking-[0.1em] text-[var(--onyx-fog)]"
                >
                  {fact}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <InstrumentFrame label="ONYX / APERTURE / 001">
              <ApertureStill stage="hero" priority />
            </InstrumentFrame>
            <a
              href="#lens"
              className="mt-5 inline-flex min-h-[44px] items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-brass)]"
            >
              Follow the aperture
              <ArrowDownIcon aria-hidden="true" className="h-4 w-4" />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
};

export default LandingHero;
