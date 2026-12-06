import { motion } from "framer-motion";
import { platformHighlights } from "../landingPageData";

const WhyOnyxSection = ({ id, currentTestimonial, setCurrentTestimonial }) => (
  <motion.section
    initial={{ opacity: 0, y: 12 }}
    whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, margin: "-60px" }}
    transition={{ duration: 0.4 }}
    id={id || "why-onyx"}
    className="border-b border-gray-800/80 py-24"
  >
    <div className="mx-auto max-w-7xl px-6">
      <div className="mb-12 max-w-2xl">
        <p className="eyebrow mb-4 text-brass-400/90">Why ONYX</p>
        <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
          Built for the team that has to prove it.
        </h2>
        <p className="mt-4 text-sm leading-relaxed text-gray-400">
          Security work is judged on evidence, not effort. ONYX keeps the trail attached to every
          finding.
        </p>
      </div>

      <div className="grid gap-px overflow-hidden rounded-panel border border-gray-800/80 bg-gray-800/60 md:grid-cols-3">
        {platformHighlights.map((highlight, index) => {
          const isActive = currentTestimonial === index;
          return (
            <button
              key={highlight.title}
              type="button"
              onClick={() => setCurrentTestimonial(index)}
              aria-pressed={isActive}
              className={`relative bg-[#0e1011] p-6 text-left transition-colors ${
                isActive ? "bg-[#141617]" : "hover:bg-[#121415]"
              }`}
            >
              <span
                className={`absolute inset-x-0 top-0 h-px transition-colors ${
                  isActive ? "bg-brass-500/70" : "bg-transparent"
                }`}
              />
              <div className="mb-8 flex items-start justify-between">
                <span className="font-mono text-[10px] tracking-[0.14em] text-brass-500">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600">
                  {highlight.category}
                </span>
              </div>
              <h3 className="text-lg font-medium leading-snug text-gray-100">{highlight.title}</h3>
              <p className="mt-3 text-xs leading-relaxed text-gray-500">{highlight.description}</p>
              <span
                className={`mt-6 block h-px w-full transition-colors ${
                  isActive ? "bg-brass-500/40" : "bg-gray-800/80"
                }`}
              />
            </button>
          );
        })}
      </div>

      <div className="mt-6 flex justify-center gap-1.5">
        {platformHighlights.map((highlight, index) => (
          <button
            key={highlight.title}
            onClick={() => setCurrentTestimonial(index)}
            aria-label={`Go to highlight ${index + 1}`}
            aria-pressed={currentTestimonial === index}
            className={`h-1 transition-all ${
              currentTestimonial === index
                ? "w-6 bg-brass-400"
                : "w-2 bg-gray-700 hover:bg-gray-600"
            }`}
          />
        ))}
      </div>
    </div>
  </motion.section>
);

export default WhyOnyxSection;
