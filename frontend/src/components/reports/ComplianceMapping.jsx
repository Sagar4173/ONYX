import { motion } from "framer-motion";
import {
  ShieldCheckIcon,
  BuildingLibraryIcon,
  DocumentCheckIcon,
  CheckCircleIcon,
  XCircleIcon,
  LightBulbIcon,
} from "@heroicons/react/24/outline";

const STANDARD_ICONS = {
  OWASP: ShieldCheckIcon,
  NIST: BuildingLibraryIcon,
  ISO27001: DocumentCheckIcon,
};

const SEVERITY_DOTS = {
  critical: "bg-red-400",
  high: "bg-orange-400",
  medium: "bg-brass-400",
  low: "bg-blue-400",
  info: "bg-gray-500",
};

const getComplianceTone = (rate) => {
  if (rate >= 80)
    return {
      text: "text-green-400",
      bar: "bg-green-500",
      track: "bg-green-500/10",
    };
  if (rate >= 50)
    return {
      text: "text-brass-300",
      bar: "bg-brass-400",
      track: "bg-brass-500/10",
    };
  return {
    text: "text-red-300",
    bar: "bg-red-500",
    track: "bg-red-500/10",
  };
};

const RECOMMENDATION_TONES = {
  red: "border-red-500/20 bg-red-500/[0.05] text-red-300",
  orange: "border-orange-500/20 bg-orange-500/[0.05] text-orange-300",
  brass: "border-brass-500/20 bg-brass-500/[0.05] text-brass-300",
  blue: "border-blue-500/20 bg-blue-500/[0.05] text-blue-300",
};

export const ComplianceMapping = ({
  COMPLIANCE_STANDARDS,
  selectedStandards,
  onToggleStandard,
  getFilteredFindings,
  mapFindingToCompliance,
}) => {
  return (
    <motion.div
      className="space-y-6"
      initial="hidden"
      animate="visible"
      variants={{
        visible: { transition: { staggerChildren: 0.06 } },
      }}
    >
      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
      >
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <h3 className="flex items-center gap-2 font-display text-2xl text-white">
              <ShieldCheckIcon className="h-6 w-6 text-brass-400" />
              Compliance Analysis
            </h3>
            <p className="mt-1 text-sm text-gray-500">
              Map security findings against industry compliance frameworks
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {Object.keys(COMPLIANCE_STANDARDS).map((std) => {
              const selected = selectedStandards.includes(std);
              return (
                <button
                  key={std}
                  onClick={() => onToggleStandard(std)}
                  className={`rounded-onyx border px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d] ${
                    selected
                      ? "border-brass-500/40 bg-brass-500/10 text-brass-200"
                      : "border-gray-800 bg-[#0b0c0d] text-gray-500 hover:border-gray-700 hover:text-gray-300"
                  }`}
                >
                  {std}
                </button>
              );
            })}
          </div>
        </div>
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        id="compliance-section"
        className="space-y-5"
      >
        {selectedStandards.map((standardKey) => {
          const standard = COMPLIANCE_STANDARDS[standardKey];
          const StandardIcon = STANDARD_ICONS[standardKey] || ShieldCheckIcon;
          const allFindings = getFilteredFindings();

          const categoryCompliance = {};
          Object.keys(standard.categories).forEach((cat) => {
            categoryCompliance[cat] = { findings: [], compliant: true, riskLevel: "low" };
          });

          allFindings.forEach((finding) => {
            const mappedCats = mapFindingToCompliance(finding, standardKey);
            mappedCats.forEach((cat) => {
              if (categoryCompliance[cat]) {
                categoryCompliance[cat].findings.push(finding);
                categoryCompliance[cat].compliant = false;
                if (finding.severity === "critical" || finding.severity === "high") {
                  categoryCompliance[cat].riskLevel = finding.severity;
                } else if (
                  categoryCompliance[cat].riskLevel === "low" &&
                  finding.severity === "medium"
                ) {
                  categoryCompliance[cat].riskLevel = "medium";
                }
              }
            });
          });

          const totalCategories = Object.keys(standard.categories).length;
          const compliantCategories = Object.values(categoryCompliance).filter(
            (c) => c.compliant
          ).length;
          const complianceRate = ((compliantCategories / totalCategories) * 100).toFixed(0);
          const rateValue = Number(complianceRate);
          const rateTone = getComplianceTone(rateValue);

          return (
            <div
              key={standardKey}
              className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]"
            >
              <div className="border-b border-gray-800/80 p-6">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="flex items-center gap-4">
                    <div className="flex h-12 w-12 items-center justify-center rounded-onyx border border-brass-500/20 bg-brass-500/[0.05]">
                      <StandardIcon className="h-6 w-6 text-brass-300" />
                    </div>
                    <div>
                      <h4 className="font-display text-xl text-white">{standard.name}</h4>
                      <p className="text-sm text-gray-500">{standard.description}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className={`font-display text-3xl leading-none ${rateTone.text}`}>
                      {complianceRate}%
                    </div>
                    <div className="mt-1 font-mono text-[9px] uppercase tracking-wider text-gray-600">
                      Compliance Rate
                    </div>
                  </div>
                </div>

                <div className="mt-5">
                  <div className={`h-1.5 overflow-hidden rounded-full ${rateTone.track}`}>
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${rateTone.bar}`}
                      style={{ width: `${complianceRate}%` }}
                    />
                  </div>
                  <div className="mt-2 flex justify-between font-mono text-[10px] uppercase tracking-wider text-gray-600">
                    <span>
                      {compliantCategories}/{totalCategories} Controls Compliant
                    </span>
                    <span>{allFindings.length} Related Findings</span>
                  </div>
                </div>
              </div>

              <div className="p-5">
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {Object.entries(standard.categories).map(([catKey, catName]) => {
                    const catData = categoryCompliance[catKey];
                    const isCompliant = catData.compliant;
                    const findingCount = catData.findings.length;

                    return (
                      <div
                        key={catKey}
                        className={`rounded-onyx border p-4 transition-colors ${
                          isCompliant
                            ? "border-green-500/20 bg-green-500/[0.03] hover:border-green-500/35"
                            : "border-red-500/20 bg-red-500/[0.03] hover:border-red-500/35"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-start gap-3">
                            <div
                              className={`flex h-8 w-8 items-center justify-center rounded-onyx border ${
                                isCompliant
                                  ? "border-green-500/25 bg-green-500/[0.07]"
                                  : "border-red-500/25 bg-red-500/[0.07]"
                              }`}
                            >
                              {isCompliant ? (
                                <CheckCircleIcon className="h-4 w-4 text-green-400" />
                              ) : (
                                <XCircleIcon className="h-4 w-4 text-red-300" />
                              )}
                            </div>
                            <div>
                              <div className="font-mono text-[10px] uppercase tracking-wider text-gray-400">
                                {catKey}
                              </div>
                              <div className="text-sm text-gray-300">{catName}</div>
                            </div>
                          </div>
                          {!isCompliant && (
                            <span
                              className={`rounded border px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider ${
                                catData.riskLevel === "critical"
                                  ? "border-red-500/30 bg-red-500/10 text-red-300"
                                  : catData.riskLevel === "high"
                                    ? "border-orange-500/30 bg-orange-500/10 text-orange-300"
                                    : "border-brass-500/30 bg-brass-500/10 text-brass-300"
                              }`}
                            >
                              {findingCount} issue{findingCount > 1 ? "s" : ""}
                            </span>
                          )}
                        </div>

                        {!isCompliant && catData.findings.length > 0 && (
                          <div className="mt-3 space-y-2 border-t border-gray-800/70 pt-3">
                            {catData.findings.slice(0, 3).map((finding, idx) => (
                              <div key={idx} className="flex items-start gap-2 text-sm">
                                <span
                                  className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${
                                    SEVERITY_DOTS[finding.severity] || SEVERITY_DOTS.info
                                  }`}
                                />
                                <span className="truncate text-gray-400">
                                  {finding.title || finding.message}
                                </span>
                              </div>
                            ))}
                            {catData.findings.length > 3 && (
                              <div className="pl-3.5 font-mono text-[10px] text-gray-600">
                                +{catData.findings.length - 3} more findings
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          );
        })}
      </motion.div>

      <motion.div
        variants={{
          hidden: { opacity: 0, y: 10 },
          visible: { opacity: 1, y: 0 },
        }}
        className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"
      >
        <h4 className="mb-4 flex items-center gap-2 font-display text-xl text-white">
          <LightBulbIcon className="h-5 w-5 text-brass-400" />
          Compliance Recommendations
        </h4>
        <div className="space-y-2.5">
          {[
            {
              priority: "Critical",
              tone: "red",
              text: "Address all critical and high severity findings to meet baseline compliance requirements.",
            },
            {
              priority: "High",
              tone: "orange",
              text: "Implement secure coding practices and code review processes to prevent injection vulnerabilities.",
            },
            {
              priority: "Medium",
              tone: "brass",
              text: "Enable comprehensive security logging and monitoring for NIST DE (Detect) compliance.",
            },
            {
              priority: "Low",
              tone: "blue",
              text: "Document security procedures and conduct regular compliance assessments.",
            },
          ].map((rec) => (
            <div
              key={rec.priority}
              className={`flex items-start gap-3 rounded-onyx border p-3 ${
                RECOMMENDATION_TONES[rec.tone]
              }`}
            >
              <span className="shrink-0 rounded border border-current px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider">
                {rec.priority}
              </span>
              <span className="text-sm leading-relaxed text-gray-300 print:text-gray-700">
                {rec.text}
              </span>
            </div>
          ))}
        </div>
      </motion.div>
    </motion.div>
  );
};
