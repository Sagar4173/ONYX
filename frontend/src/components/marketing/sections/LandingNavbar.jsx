import { motion, AnimatePresence } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { OnyxLogo } from "../../common";

const navLinks = [
  { name: "Features", id: "features" },
  { name: "Scanners", id: "scanners" },
  { name: "Pricing", id: "pricing" },
  { name: "Why ONYX", id: "why-onyx" },
];

const LandingNavbar = ({ scrollY, isNavOpen, setIsNavOpen, scrollToSection }) => {
  const navigate = useNavigate();

  return (
    <nav
      className={`fixed inset-x-0 top-0 z-50 transition-colors duration-300 ${
        scrollY > 40
          ? "border-b border-gray-800/80 bg-[#0b0c0d]/95"
          : "border-b border-transparent bg-transparent"
      }`}
    >
      <div className="mx-auto max-w-7xl px-6">
        <div className="flex h-[72px] items-center justify-between">
          <Link
            to="/"
            className="flex items-center gap-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
            aria-label="ONYX home"
          >
            <OnyxLogo className="h-8 w-8" />
            <span className="flex flex-col">
              <span className="font-display text-2xl leading-none tracking-wide text-white">
                ONYX
              </span>
              <span className="mt-1 font-mono text-[8px] uppercase tracking-[0.22em] text-gray-600">
                Security Intelligence
              </span>
            </span>
          </Link>

          <div className="hidden items-center gap-8 md:flex">
            {navLinks.map((item) => (
              <button
                key={item.id}
                onClick={() => scrollToSection(item.id)}
                className="group relative py-2 text-[13px] text-gray-400 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                {item.name}
                <span className="absolute inset-x-0 -bottom-px h-px scale-x-0 bg-brass-400 transition-transform duration-200 group-hover:scale-x-100" />
              </button>
            ))}
          </div>

          <div className="hidden items-center gap-5 md:flex">
            <button
              onClick={() => navigate("/login")}
              className="text-[13px] text-gray-400 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
            >
              Sign in
            </button>
            <button
              onClick={() => navigate("/register")}
              className="group inline-flex items-center gap-2 rounded-onyx bg-white px-4 py-2 text-[13px] font-semibold text-gray-950 transition-colors hover:bg-brass-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 focus-visible:ring-offset-2 focus-visible:ring-offset-gray-950"
            >
              Start free trial
              <ArrowRightIcon
                className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5"
                aria-hidden="true"
              />
            </button>
          </div>

          <button
            onClick={() => setIsNavOpen(!isNavOpen)}
            aria-label={isNavOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={isNavOpen}
            className="rounded-onyx border border-gray-800 p-2 text-gray-400 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 md:hidden"
          >
            <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              {isNavOpen ? (
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={1.75}
                  d="M6 18L18 6M6 6l12 12"
                />
              ) : (
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={1.75}
                  d="M4 6h16M4 12h16M4 18h16"
                />
              )}
            </svg>
          </button>
        </div>

        <AnimatePresence>
          {isNavOpen && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2, ease: "easeInOut" }}
              className="overflow-hidden md:hidden"
            >
              <div className="flex flex-col gap-1 border-t border-gray-800/80 py-4">
                {navLinks.map((item) => (
                  <button
                    key={item.id}
                    onClick={() => scrollToSection(item.id)}
                    className="py-2.5 text-left text-sm text-gray-400 transition-colors hover:text-white"
                  >
                    {item.name}
                  </button>
                ))}
                <div className="mt-3 flex gap-3 border-t border-gray-800/80 pt-4">
                  <button
                    onClick={() => {
                      setIsNavOpen(false);
                      navigate("/login");
                    }}
                    className="flex-1 rounded-onyx border border-gray-700 py-2.5 text-sm font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white"
                  >
                    Sign in
                  </button>
                  <button
                    onClick={() => {
                      setIsNavOpen(false);
                      navigate("/register");
                    }}
                    className="flex-1 rounded-onyx bg-white py-2.5 text-sm font-semibold text-gray-950 transition-colors hover:bg-brass-100"
                  >
                    Start free
                  </button>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </nav>
  );
};

export default LandingNavbar;
