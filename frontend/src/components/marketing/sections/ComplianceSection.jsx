import { motion } from "framer-motion";
import { complianceFrameworks } from "../landingPageData";

const complianceStandards = [
  { name: "OWASP Top 10", desc: "Mapping" },
  { name: "NIST 800-53", desc: "Controls" },
  { name: "ISO 27001", desc: "Framework" },
  { name: "PCI-DSS", desc: "Checks" },
  { name: "HIPAA", desc: "Rules" },
  { name: "SOC 2", desc: "Controls" },
];

const reveal = {
  initial: { opacity: 0, y: 12 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: "-60px" },
  transition: { duration: 0.35 },
};

const ComplianceSection = () => (
  <>
    <motion.section {...reveal} className="border-b border-gray-800/80 bg-[#0e1011] py-14">
      <div className="mx-auto max-w-7xl px-6">
        <p className="eyebrow mb-8 text-gray-500">Compliance frameworks supported</p>
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-onyx border border-gray-800/80 bg-gray-800/50 sm:grid-cols-3 lg:grid-cols-6">
          {complianceStandards.map((standard, index) => (
            <div
              key={standard.name}
              className="group flex flex-col gap-1.5 bg-[#0f1112] px-4 py-4 transition-colors hover:bg-[#141617]"
            >
              <span className="font-mono text-[9px] tracking-[0.14em] text-gray-600">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="text-[13px] font-medium leading-tight text-gray-200">
                {standard.name}
              </span>
              <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-brass-500">
                {standard.desc}
              </span>
            </div>
          ))}
        </div>
      </div>
    </motion.section>

    <motion.section {...reveal} className="border-b border-gray-800/80 py-24">
      <div className="mx-auto max-w-7xl px-6">
        <div className="mb-12 max-w-2xl">
          <p className="eyebrow mb-4 text-brass-400/90">Automated compliance</p>
          <h3 className="font-display text-3xl leading-[1.05] tracking-tight text-white md:text-4xl">
            Audit-ready from the first scan.
          </h3>
          <p className="mt-4 text-sm leading-relaxed text-gray-400">
            Findings are mapped to the frameworks your customers and auditors already ask about.
            Reports export with evidence, not just a score.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {complianceFrameworks.map((framework, index) => (
            <div
              key={framework.name}
              className="flex items-center gap-3 rounded-onyx border border-gray-800/80 bg-gray-900/30 px-3.5 py-2.5 transition-colors hover:border-gray-700"
            >
              <span className="font-mono text-[9px] tracking-[0.14em] text-brass-500">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="text-xs font-medium text-gray-300">{framework.name}</span>
            </div>
          ))}
        </div>
      </div>
    </motion.section>
  </>
);

export default ComplianceSection;
