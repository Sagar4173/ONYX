import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";

const ClosingCtaSection = () => {
  const scrollToFieldManual = () => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
    document.getElementById("field-manual")?.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };

  return (
    <section
      id="start"
      aria-labelledby="start-title"
      className="border-b border-[var(--onyx-line)] py-24 md:py-32"
    >
      <div className="mx-auto max-w-3xl px-6 text-center">
        <div
          aria-hidden="true"
          className="mx-auto mb-8 flex h-20 w-20 items-center justify-center rounded-full border border-[var(--onyx-brass)]/40"
        >
          <div className="flex h-12 w-12 items-center justify-center rounded-full border border-[var(--onyx-line-strong)]">
            <div className="h-4 w-4 rotate-45 border border-[var(--onyx-brass)]" />
          </div>
        </div>
        <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--onyx-brass)]">
          START HERE
        </p>
        <h2
          id="start-title"
          className="mt-5 font-display text-[clamp(2.5rem,5vw,4.5rem)] leading-[0.96] tracking-tight text-[var(--onyx-bone)]"
        >
          Make every merge <em className="text-[var(--onyx-brass)]">provable</em>.
        </h2>
        <p className="mx-auto mt-5 max-w-xl text-sm leading-relaxed text-[var(--onyx-fog)] md:text-base">
          Scan the source, keep the evidence, and gate the pull request with the same software.
        </p>
        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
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
        <Link
          to="/documentation"
          className="mt-6 inline-flex min-h-[44px] items-center gap-2 text-sm text-[var(--onyx-fog)] underline decoration-[var(--onyx-line-strong)] underline-offset-4 hover:text-[var(--onyx-bone)]"
        >
          Read the docs
          <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
        </Link>
      </div>
    </section>
  );
};

export default ClosingCtaSection;
