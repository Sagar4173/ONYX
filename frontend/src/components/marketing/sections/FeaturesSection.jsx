import React from "react";
import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import {
  CpuChipIcon,
  ExclamationTriangleIcon,
  LockClosedIcon,
  ArrowRightIcon,
  CheckCircleIcon,
} from "@heroicons/react/24/outline";
import { features, scanners } from "../landingPageData";

const LiveCodeDemo = ({ setShowFixModal }) => (
  <div className="mb-20 overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011] shadow-panel">
    <div className="flex items-center justify-between border-b border-gray-800/80 px-5 py-3">
      <div className="flex items-center gap-3">
        <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-gray-600">
          Finding trace
        </span>
        <span className="font-mono text-[11px] text-gray-400">auth_controller.py</span>
      </div>
      <div className="flex items-center gap-2">
        <span className="h-1.5 w-1.5 rounded-full bg-brass-400" />
        <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-brass-400">
          Static analysis complete
        </span>
      </div>
    </div>

    <div className="grid lg:grid-cols-[1.25fr_1fr]">
      <div className="border-b border-gray-800/80 p-5 font-mono text-[12.5px] leading-relaxed lg:border-b-0 lg:border-r">
        <div className="flex">
          <div className="w-8 flex-shrink-0 select-none pr-4 text-right text-gray-700">
            1<br />2<br />3<br />4<br />5<br />6<br />7<br />8<br />9
          </div>
          <div className="min-w-0 flex-1 overflow-x-auto">
            <pre className="text-gray-300">
              <span className="text-bronze-300">def</span>{" "}
              <span className="text-brass-300">authenticate_user</span>(username, password):{"\n"}
              <span className="text-gray-600"> # untrusted input reaches SQL</span>
              {"\n"}
              <span className="relative block">
                <span className="absolute -left-3 top-0 h-full w-px bg-red-500/70" />
                <span className="bg-red-500/10 px-1 text-red-300">
                  query = f"SELECT * FROM users WHERE name=&apos;{"{"}username{"}"}&apos;"
                </span>
              </span>
              {"\n"}
              <span className="text-gray-600"> # credential material in source</span>
              {"\n"}
              <span className="relative block">
                <span className="absolute -left-3 top-0 h-full w-px bg-amber-500/70" />
                <span className="bg-amber-500/10 px-1 text-amber-300">
                  api_key = "sk-prod-12345-secret-key"
                </span>
              </span>
              {"\n"}
              <span className="text-bronze-300">return</span> db.execute(query)
            </pre>
          </div>
        </div>
      </div>

      <div className="p-5">
        <div className="mb-4 flex items-center gap-2">
          <CpuChipIcon className="h-4 w-4 text-brass-400" />
          <span className="text-[11px] font-medium uppercase tracking-[0.08em] text-gray-300">
            Detections
          </span>
          <span className="ml-auto font-mono text-[9px] tracking-[0.1em] text-gray-600">0.8s</span>
        </div>

        <div className="space-y-3">
          <div className="rounded-onyx border border-red-900/50 bg-red-950/20 p-4">
            <div className="mb-1.5 flex items-center gap-2">
              <ExclamationTriangleIcon className="h-3.5 w-3.5 text-red-400" />
              <span className="text-xs font-medium text-red-300">SQL injection</span>
              <span className="ml-auto font-mono text-[9px] uppercase tracking-[0.12em] text-red-400/80">
                Critical
              </span>
            </div>
            <p className="text-[11px] leading-relaxed text-gray-400">
              Line 3 — user input is interpolated directly into the query.
            </p>
            <button
              onClick={() => setShowFixModal("sql")}
              className="mt-2.5 flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.1em] text-brass-400 transition-colors hover:text-brass-300"
            >
              View fix <ArrowRightIcon className="h-3 w-3" />
            </button>
          </div>

          <div className="rounded-onyx border border-amber-900/50 bg-amber-950/20 p-4">
            <div className="mb-1.5 flex items-center gap-2">
              <LockClosedIcon className="h-3.5 w-3.5 text-amber-400" />
              <span className="text-xs font-medium text-amber-300">Hardcoded secret</span>
              <span className="ml-auto font-mono text-[9px] uppercase tracking-[0.12em] text-amber-400/80">
                High
              </span>
            </div>
            <p className="text-[11px] leading-relaxed text-gray-400">
              Line 5 — an API key is committed in source.
            </p>
            <button
              onClick={() => setShowFixModal("secret")}
              className="mt-2.5 flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.1em] text-brass-400 transition-colors hover:text-brass-300"
            >
              View fix <ArrowRightIcon className="h-3 w-3" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
);

const FeaturesSection = ({ id, activeFeature, setActiveFeature, setShowFixModal }) => {
  const navigate = useNavigate();
  const active = features[activeFeature];

  return (
    <section id={id || "features"} className="border-b border-gray-800/80 py-24">
      <div className="mx-auto max-w-7xl px-6">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: "-80px" }}
          transition={{ duration: 0.4 }}
          className="mb-14 max-w-2xl"
        >
          <p className="eyebrow mb-4 text-brass-400/90">Core capabilities</p>
          <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
            One stack, from first signal to closure.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-gray-400 md:text-base">
            {scanners.length} scanners and dual AI review produce located findings, an evidence
            trail, and a remediation path your team can actually execute.
          </p>
        </motion.div>

        <LiveCodeDemo setShowFixModal={setShowFixModal} />

        <div className="grid gap-8 lg:grid-cols-[1.15fr_1fr]">
          <div className="space-y-px overflow-hidden rounded-onyx border border-gray-800/80 bg-gray-800/60">
            {features.map((feature, index) => (
              <button
                key={feature.title}
                type="button"
                onClick={() => setActiveFeature(index)}
                aria-pressed={activeFeature === index}
                className={`group relative w-full px-5 py-4 text-left transition-colors ${
                  activeFeature === index ? "bg-[#141617]" : "bg-[#0e1011] hover:bg-[#121415]"
                }`}
              >
                {activeFeature === index && (
                  <span className="absolute left-0 top-1/2 h-8 w-px -translate-y-1/2 bg-brass-400" />
                )}
                <div className="flex items-start gap-4">
                  <div className="mt-0.5 flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-onyx border border-gray-700/70 bg-gray-900/60">
                    <feature.icon className="h-4 w-4 text-brass-300" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="text-sm font-medium text-gray-100">{feature.title}</h3>
                      <span className="flex-shrink-0 font-mono text-[10px] tracking-[0.1em] text-gray-500">
                        {feature.stats}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-gray-500">
                      {feature.description}
                    </p>
                  </div>
                </div>
              </button>
            ))}
          </div>

          <div className="relative overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011] p-6 lg:sticky lg:top-28 lg:h-fit">
            <div className="mb-8 flex items-start justify-between">
              <div className="flex h-11 w-11 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/10">
                {React.createElement(active.icon, { className: "h-5 w-5 text-brass-300" })}
              </div>
              <span className="font-display text-5xl leading-none text-gray-800">
                {String(activeFeature + 1).padStart(2, "0")}
              </span>
            </div>

            <h3 className="font-display text-3xl leading-none tracking-tight text-white">
              {active.title}
            </h3>
            <p className="mt-3 text-sm leading-relaxed text-gray-400">{active.description}</p>

            <div className="my-6 flex items-baseline gap-3 border-y border-gray-800/80 py-4">
              <span className="font-display text-4xl leading-none text-brass-300">
                {active.stats}
              </span>
              <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-500">
                Performance metric
              </span>
            </div>

            <div className="mb-7 space-y-2.5">
              {active.details.map((detail) => (
                <div key={detail} className="flex items-start gap-2.5">
                  <CheckCircleIcon className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-brass-500" />
                  <span className="text-xs leading-relaxed text-gray-400">{detail}</span>
                </div>
              ))}
            </div>

            <button
              onClick={() => navigate("/register")}
              className="flex w-full items-center justify-center gap-2 rounded-onyx bg-brass-500 px-4 py-2.5 text-[13px] font-medium text-gray-950 transition-colors hover:bg-brass-400"
            >
              Get started
              <ArrowRightIcon className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
};

export default FeaturesSection;
