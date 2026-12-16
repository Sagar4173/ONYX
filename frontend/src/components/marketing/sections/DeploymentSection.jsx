import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { CheckCircleIcon } from "@heroicons/react/24/outline";
import { deploymentOptions } from "../landingPageData";

const DeploymentSection = ({ id }) => {
  const navigate = useNavigate();

  const handleAction = (action) => {
    if (action === "register") {
      navigate("/register");
      return;
    }
    if (action === "docs") {
      navigate("/documentation");
      return;
    }
    if (action === "github") {
      window.open("https://github.com/Sagar4173/ONYX", "_blank", "noopener,noreferrer");
    }
  };

  return (
    <motion.section
      initial={{ opacity: 0, y: 12 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.4 }}
      id={id || "deployment"}
      className="border-b border-gray-800/80 py-24"
    >
      <div className="mx-auto max-w-7xl px-6">
        <div className="mb-12 max-w-2xl">
          <p className="eyebrow mb-4 text-brass-400/90">Deployment</p>
          <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
            Run it hosted, self-hosted, or from source.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-gray-400">
            There are no paid plans, trials, or billing. Use the public deployment or run the same
            stack yourself.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          {deploymentOptions.map((option) => (
            <div
              key={option.name}
              className={`relative flex flex-col rounded-panel border p-6 ${
                option.popular
                  ? "border-brass-500/40 bg-brass-500/[0.04]"
                  : "border-gray-800/80 bg-[#0e1011]"
              }`}
            >
              {option.popular && (
                <span className="absolute -top-2.5 left-6 rounded-full border border-brass-500/40 bg-[#0b0c0d] px-2.5 py-0.5 font-mono text-[9px] uppercase tracking-[0.12em] text-brass-300">
                  Public instance
                </span>
              )}

              <div className="mb-7 border-b border-gray-800/80 pb-6">
                <div className="mb-4 flex items-baseline justify-between">
                  <h3 className="text-sm font-medium text-gray-200">{option.name}</h3>
                  <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600">
                    {option.period}
                  </span>
                </div>
                <div className="flex items-baseline gap-1.5">
                  <span className="font-display text-5xl leading-none tracking-tight text-white">
                    {option.price}
                  </span>
                </div>
                <p className="mt-3 text-xs leading-relaxed text-gray-500">{option.description}</p>
              </div>

              <ul className="mb-8 flex-1 space-y-2.5">
                {option.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-2.5">
                    <CheckCircleIcon className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-brass-500" />
                    <span className="text-xs leading-relaxed text-gray-400">{feature}</span>
                  </li>
                ))}
              </ul>

              <button
                onClick={() => handleAction(option.action)}
                className={`w-full rounded-onyx px-4 py-2.5 text-[13px] font-medium transition-colors ${
                  option.popular
                    ? "bg-brass-500 text-gray-950 hover:bg-brass-400"
                    : "border border-gray-700 text-gray-300 hover:border-gray-600 hover:text-white"
                }`}
              >
                {option.cta}
              </button>
            </div>
          ))}
        </div>
      </div>
    </motion.section>
  );
};

export default DeploymentSection;
