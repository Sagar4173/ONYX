import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  ArrowRightIcon,
  LockClosedIcon,
  ClockIcon,
  CheckCircleIcon,
} from "@heroicons/react/24/outline";
import { OnyxLogo } from "../../common";

const CTASection = ({ id }) => {
  const navigate = useNavigate();

  return (
    <motion.section
      initial={{ opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: 0.4 }}
      id={id || "contact"}
      className="border-b border-gray-800/80 py-24"
    >
      <div className="mx-auto max-w-7xl px-6">
        <div className="relative overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011] px-6 py-16 text-center md:px-16">
          <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-brass-500/40 to-transparent" />
          <div className="mx-auto mb-8 flex h-14 w-14 items-center justify-center rounded-panel border border-brass-500/25 bg-brass-500/[0.07]">
            <OnyxLogo variant="glow" className="h-8 w-8" />
          </div>

          <p className="eyebrow mb-4 text-brass-400/90">Start here</p>
          <h2 className="mx-auto max-w-2xl font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
            Know what is exposed before someone else does.
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-sm leading-relaxed text-gray-400">
            Point ONYX at a repository, run a scan, or wire gate-v1 into CI. Registration is open,
            with no paid plans or trials.
          </p>

          <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <button
              onClick={() => navigate("/register")}
              className="group inline-flex items-center justify-center gap-2 rounded-onyx bg-brass-500 px-6 py-3 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-400"
            >
              Create account
              <ArrowRightIcon className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </button>
            <button
              onClick={() => navigate("/documentation")}
              className="inline-flex items-center justify-center rounded-onyx border border-gray-700 px-6 py-3 text-sm font-medium text-gray-300 transition-colors hover:border-gray-600 hover:text-white"
            >
              Read the docs
            </button>
          </div>

          <div className="mt-10 flex flex-wrap items-center justify-center gap-x-7 gap-y-3 border-t border-gray-800/80 pt-7">
            {[
              { icon: LockClosedIcon, label: "Scoped API tokens" },
              { icon: ClockIcon, label: "Changed-files-only gate" },
              { icon: CheckCircleIcon, label: "Self-hosted option" },
            ].map(({ icon: Icon, label }) => (
              <div key={label} className="flex items-center gap-2">
                <Icon className="h-3.5 w-3.5 text-brass-500" />
                <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                  {label}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </motion.section>
  );
};

export default CTASection;
