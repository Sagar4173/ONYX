import { motion } from "framer-motion";
import { useMemo } from "react";
import { scanners } from "../landingPageData";

const categoryTabs = [
  { id: "sast", label: "SAST" },
  { id: "secrets", label: "Secrets" },
  { id: "sca", label: "SCA" },
  { id: "dast", label: "DAST" },
  { id: "container", label: "Container" },
  { id: "iac", label: "IaC" },
];

const categoryCounts = scanners.reduce((counts, scanner) => {
  const category = scanner.category.toLowerCase();
  counts[category] = (counts[category] || 0) + 1;
  return counts;
}, {});

const tabs = [
  { id: "all", label: "All tools", count: scanners.length },
  ...categoryTabs.map((tab) => ({ ...tab, count: categoryCounts[tab.id] || 0 })),
];

const ScannersSection = ({ activeTab, setActiveTab }) => {
  const filteredScanners = useMemo(
    () =>
      activeTab === "all"
        ? scanners
        : scanners.filter((s) => s.category.toLowerCase() === activeTab),
    [activeTab]
  );

  return (
    <motion.section
      initial={{ opacity: 0, y: 12 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.4 }}
      id="scanners"
      className="border-b border-gray-800/80 py-24"
    >
      <div className="mx-auto max-w-7xl px-6">
        <div className="mb-12 flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
          <div className="max-w-2xl">
            <p className="eyebrow mb-4 text-brass-400/90">Security arsenal</p>
            <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
              {scanners.length} scanners. One queue.
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-gray-400">
              Open-source tools run behind a single finding model, so coverage does not mean a
              dashboard per tool. Several scanners depend on binaries installed on the host;{" "}
              <code className="font-mono text-gray-300">/health</code> reports which are available,
              so a deployment may run fewer than the full inventory.
            </p>
          </div>
          <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-gray-600">
            {filteredScanners.length} of {scanners.length} instruments
          </span>
        </div>

        <div className="mb-8 flex flex-wrap gap-1.5">
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                aria-pressed={isActive}
                className={`rounded-onyx border px-3 py-1.5 text-[11px] font-medium transition-colors ${
                  isActive
                    ? "border-brass-500/40 bg-brass-500/10 text-brass-300"
                    : "border-gray-800 text-gray-500 hover:border-gray-700 hover:text-gray-300"
                }`}
              >
                {tab.label}
                <span className="ml-1.5 font-mono text-[9px] opacity-60">{tab.count}</span>
              </button>
            );
          })}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {filteredScanners.map((scanner) => (
            <div
              key={scanner.name}
              className="group rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 transition-colors hover:border-gray-700"
            >
              <div className="mb-4 flex items-center justify-between">
                <span className="font-mono text-[10px] tracking-[0.14em] text-brass-500">
                  {String(scanners.indexOf(scanner) + 1).padStart(2, "0")}
                </span>
                <span className="rounded-full border border-gray-800 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-gray-500 group-hover:border-gray-700">
                  {scanner.category}
                </span>
              </div>
              <h4 className="text-sm font-medium text-gray-100">{scanner.name}</h4>
              <p className="mt-1 text-[11px] text-brass-400/90">{scanner.description}</p>
              <p className="mt-3 text-xs leading-relaxed text-gray-500">{scanner.what}</p>
            </div>
          ))}
        </div>

        <div className="mt-6 flex items-center justify-between">
          <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600">
            Showing {filteredScanners.length} scanners
          </span>
          <span className="mx-6 hidden h-px flex-1 bg-gray-800/80 sm:block" />
          <span className="hidden font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600 sm:block">
            Unified finding schema
          </span>
        </div>
      </div>
    </motion.section>
  );
};

export default ScannersSection;
