import { motion } from "framer-motion";
import { complianceFrameworks } from "../landingPageData";

const reveal = {
  initial: { opacity: 0, y: 12 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: "-60px" },
  transition: { duration: 0.35 },
};

const mappingNotes = [
  {
    title: "Framework mappings",
    desc: "Findings are keyed to controls in the mapped frameworks, with CWE context kept on each finding.",
  },
  {
    title: "Evidence exports",
    desc: "Compliance assessment exports are JSON; scan reports support JSON, PDF, and CSV.",
  },
  {
    title: "Clear boundary",
    desc: "These are mapping and reporting aids for your own process, not an audit or certification.",
  },
];

const ComplianceSection = () => (
  <>
    <motion.section {...reveal} className="border-b border-gray-800/80 bg-[#0e1011] py-14">
      <div className="mx-auto max-w-7xl px-6">
        <p className="eyebrow mb-8 text-gray-500">Compliance framework mappings</p>
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-onyx border border-gray-800/80 bg-gray-800/50 sm:grid-cols-3 lg:grid-cols-5">
          {complianceFrameworks.map((framework, index) => (
            <div
              key={framework.name}
              className="group flex flex-col gap-1.5 bg-[#0f1112] px-4 py-4 transition-colors hover:bg-[#141617]"
            >
              <span className="font-mono text-[9px] tracking-[0.14em] text-gray-600">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="text-[13px] font-medium leading-tight text-gray-200">
                {framework.name}
              </span>
              <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-brass-500">
                Mapping
              </span>
            </div>
          ))}
        </div>
      </div>
    </motion.section>

    <motion.section {...reveal} className="border-b border-gray-800/80 py-24">
      <div className="mx-auto max-w-7xl px-6">
        <div className="mb-12 max-w-2xl">
          <p className="eyebrow mb-4 text-brass-400/90">Compliance reporting</p>
          <h3 className="font-display text-3xl leading-[1.05] tracking-tight text-white md:text-4xl">
            Mappings are not a certification.
          </h3>
          <p className="mt-4 text-sm leading-relaxed text-gray-400">
            ONYX maps findings to controls across {complianceFrameworks.length} frameworks and
            exports reports that summarize that evidence. It does not certify your organization,
            replace an auditor, or guarantee compliance with any regulation.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          {mappingNotes.map((note, index) => (
            <div
              key={note.title}
              className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
            >
              <span className="font-mono text-[9px] tracking-[0.14em] text-brass-500">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h4 className="mt-6 text-sm font-medium text-gray-100">{note.title}</h4>
              <p className="mt-2 text-xs leading-relaxed text-gray-500">{note.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </motion.section>
  </>
);

export default ComplianceSection;
