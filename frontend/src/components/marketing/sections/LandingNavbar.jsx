import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { OnyxLockup } from "../../common";

const sectionLinks = [
  { label: "The Lens", id: "lens" },
  { label: "Product", id: "product" },
  { label: "Field Manual", id: "field-manual" },
  { label: "Coverage", id: "coverage" },
];

const LandingNavbar = () => {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const triggerRef = useRef(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const scrollTo = (id) => {
    setOpen(false);
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    document.getElementById(id)?.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  };

  const sectionLink = (item, className) => (
    <a
      key={item.id}
      href={`#${item.id}`}
      onClick={(event) => {
        event.preventDefault();
        scrollTo(item.id);
      }}
      className={className}
    >
      {item.label}
    </a>
  );

  return (
    <header
      className={`fixed inset-x-0 top-0 z-50 transition-colors duration-200 ${
        scrolled
          ? "border-b border-[var(--onyx-line)] bg-[#0b0c0d]/95"
          : "border-b border-transparent bg-transparent"
      }`}
    >
      <div className="mx-auto flex h-[72px] max-w-[1320px] items-center justify-between px-6">
        <Link
          to="/"
          aria-label="ONYX home"
          className="inline-flex min-h-[44px] items-center text-[var(--onyx-bone)]"
        >
          <OnyxLockup size={40} tagline={false} />
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-7 md:flex">
          {sectionLinks.map((item) =>
            sectionLink(
              item,
              "inline-flex min-h-[44px] items-center text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
            )
          )}
          <Link
            to="/documentation"
            className="inline-flex min-h-[44px] items-center text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
          >
            Docs
          </Link>
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          <Link
            to="/login"
            className="inline-flex min-h-[44px] items-center px-3 text-[13px] text-[var(--onyx-fog)] transition-colors hover:text-[var(--onyx-bone)]"
          >
            Sign in
          </Link>
          <Link
            to="/register"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-onyx bg-[var(--onyx-bone)] px-4 text-[13px] font-semibold text-[var(--onyx-canvas)] transition-colors hover:bg-white"
          >
            Create account
            <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
          </Link>
        </div>

        <button
          ref={triggerRef}
          type="button"
          onClick={() => setOpen((value) => !value)}
          aria-label={open ? "Close navigation menu" : "Open navigation menu"}
          aria-expanded={open}
          aria-controls="landing-mobile-menu"
          className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] text-[var(--onyx-bone)] md:hidden"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            className="h-5 w-5"
            fill="none"
            stroke="currentColor"
          >
            {open ? (
              <path strokeLinecap="round" strokeWidth="1.75" d="M6 18 18 6M6 6l12 12" />
            ) : (
              <path strokeLinecap="round" strokeWidth="1.75" d="M4 6h16M4 12h16M4 18h16" />
            )}
          </svg>
        </button>
      </div>

      {open ? (
        <div
          id="landing-mobile-menu"
          role="group"
          aria-label="Mobile navigation"
          className="border-t border-[var(--onyx-line)] bg-[var(--onyx-canvas)] md:hidden"
        >
          <div className="mx-auto flex max-w-[1320px] flex-col px-6 py-4">
            {sectionLinks.map((item) =>
              sectionLink(
                item,
                "inline-flex min-h-[44px] items-center border-b border-[var(--onyx-line)] text-sm text-[var(--onyx-fog)]"
              )
            )}
            <Link
              to="/documentation"
              onClick={() => setOpen(false)}
              className="inline-flex min-h-[44px] items-center border-b border-[var(--onyx-line)] text-sm text-[var(--onyx-fog)]"
            >
              Docs
            </Link>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <Link
                to="/login"
                onClick={() => setOpen(false)}
                className="inline-flex min-h-[44px] items-center justify-center rounded-onyx border border-[var(--onyx-line-strong)] text-sm text-[var(--onyx-bone)]"
              >
                Sign in
              </Link>
              <Link
                to="/register"
                onClick={() => setOpen(false)}
                className="inline-flex min-h-[44px] items-center justify-center rounded-onyx bg-[var(--onyx-bone)] text-sm font-semibold text-[var(--onyx-canvas)]"
              >
                Create account
              </Link>
            </div>
          </div>
        </div>
      ) : null}
    </header>
  );
};

export default LandingNavbar;
