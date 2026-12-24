import { useState } from "react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import {
  DocumentIcon,
  LightBulbIcon,
  ArrowTopRightOnSquareIcon,
  CodeBracketIcon,
} from "@heroicons/react/24/outline";
import { SeverityBadge } from "./ReportBadges";
import { SecretFindingChips } from "./SecretFindingChips";
import { LabelControls } from "../triage/LabelControls";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import CodeViewerModal from "./CodeViewerModal";

const FindingCard = ({ finding, index, reportId, scanId, focused = false, onSelect }) => {
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId });
  const [codeOpen, setCodeOpen] = useState(false);
  const isExampleFile = finding.metadata?.is_example_file;
  const isLikelyReal = finding.metadata?.is_likely_real !== false;
  const isSecretFinding =
    finding.scanner?.toLowerCase() === "gitleaks" ||
    finding.title?.toLowerCase().includes("secret") ||
    finding.title?.toLowerCase().includes("credential");

  return (
    <motion.div
      key={index}
      data-finding-card
      onMouseDown={() => onSelect?.()}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.03, duration: 0.25 }}
      className={`rounded-panel border border-gray-800/80 bg-[#0e1011] p-4 sm:p-6 ${
        isSecretFinding && !isLikelyReal
          ? "border-l-2 border-l-blue-400/70 bg-blue-500/[0.03]"
          : isSecretFinding && isExampleFile && isLikelyReal
            ? "border-l-2 border-l-orange-400/70 bg-orange-500/[0.03]"
            : ""
      }${focused ? " ring-1 ring-brass-400/40" : ""}`}
    >
      <div className="mb-4 flex items-start justify-between">
        <div className="min-w-0 flex-1">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <SeverityBadge severity={finding.severity} />
            <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
              {finding.scanner}
            </span>

            <SecretFindingChips finding={finding} />
          </div>

          <h4 className="mb-2 break-words text-base font-medium sm:text-lg">
            <Link
              to={`/report/${reportId}/finding/${finding.id}`}
              className="text-white transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
            >
              {finding.title}
            </Link>
          </h4>

          <div className="mb-3" onMouseDown={(e) => e.stopPropagation()}>
            <LabelControls
              compact
              value={finding.triage_label}
              disabled={isPending}
              onChange={(label) => labelFinding({ findingId: finding.id, label })}
            />
          </div>

          {isSecretFinding && finding.metadata?.calculated_entropy && (
            <div className="mb-2 flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-gray-500">
              <span>Entropy:</span>
              <div className="h-1.5 w-24 overflow-hidden rounded-full bg-gray-800">
                <div
                  className={`h-full ${
                    finding.metadata.calculated_entropy > 4
                      ? "bg-red-500"
                      : finding.metadata.calculated_entropy > 3
                        ? "bg-brass-400"
                        : "bg-green-500"
                  }`}
                  style={{
                    width: `${Math.min(finding.metadata.calculated_entropy * 15, 100)}%`,
                  }}
                />
              </div>
              <span
                className={
                  finding.metadata.calculated_entropy > 4
                    ? "text-red-300"
                    : finding.metadata.calculated_entropy > 3
                      ? "text-brass-300"
                      : "text-green-400"
                }
              >
                {finding.metadata.calculated_entropy.toFixed(2)}
                {finding.metadata.calculated_entropy > 4
                  ? " (High - Likely Real)"
                  : finding.metadata.calculated_entropy > 3
                    ? " (Medium)"
                    : " (Low - Likely Fake)"}
              </span>
            </div>
          )}

          <p className="mb-3 text-sm leading-relaxed text-gray-400">{finding.description}</p>

          {finding.file_path && (
            <div className="mb-2 flex items-center gap-1.5 break-all font-mono text-[10px] text-gray-500">
              <DocumentIcon className="h-3.5 w-3.5 shrink-0" />
              {finding.source_url ? (
                <>
                  <a
                    href={finding.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Open ${finding.file_path}${finding.line_number ? `:${finding.line_number}` : ""} in repository`}
                    title="Open this file and line on the source host"
                    onClick={(event) => event.stopPropagation()}
                    onMouseDown={(event) => event.stopPropagation()}
                    className="inline-flex min-w-0 items-center gap-1 break-all text-left text-gray-400 underline decoration-gray-700 decoration-dotted underline-offset-2 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    <span>{finding.file_path}</span>
                    {finding.line_number ? `:${finding.line_number}` : ""}
                    <ArrowTopRightOnSquareIcon className="h-3 w-3 shrink-0" />
                  </a>
                  <button
                    type="button"
                    onClick={(event) => {
                      event.stopPropagation();
                      setCodeOpen(true);
                    }}
                    onMouseDown={(event) => event.stopPropagation()}
                    aria-label={`View captured code for ${finding.file_path}${finding.line_number ? `:${finding.line_number}` : ""}`}
                    title="View captured code context"
                    className="rounded p-0.5 text-gray-600 transition-colors hover:bg-white/[0.05] hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                  >
                    <CodeBracketIcon className="h-3.5 w-3.5" />
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={(event) => {
                    event.stopPropagation();
                    setCodeOpen(true);
                  }}
                  onMouseDown={(event) => event.stopPropagation()}
                  aria-label={`View code for ${finding.file_path}${finding.line_number ? `:${finding.line_number}` : ""}`}
                  title="Open code context"
                  className="min-w-0 break-all text-left text-gray-400 underline decoration-gray-700 decoration-dotted underline-offset-2 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                >
                  <span>{finding.file_path}</span>
                  {finding.line_number ? `:${finding.line_number}` : ""}
                </button>
              )}
            </div>
          )}

          {finding.remediation && (
            <div
              className={`mt-4 rounded-onyx border p-4 ${
                isSecretFinding && !isLikelyReal
                  ? "border-blue-500/25 bg-blue-500/[0.04]"
                  : "border-green-500/25 bg-green-500/[0.04]"
              }`}
            >
              <h5
                className={`mb-2 flex items-center font-mono text-[10px] uppercase tracking-wider ${
                  isSecretFinding && !isLikelyReal ? "text-blue-300" : "text-green-400"
                }`}
              >
                <LightBulbIcon className="mr-1 h-3.5 w-3.5" />
                {isSecretFinding && !isLikelyReal ? "Context" : "Remediation"}
              </h5>
              <p className="whitespace-pre-line text-sm leading-relaxed text-gray-300">
                {finding.remediation}
              </p>
            </div>
          )}
        </div>
      </div>
      <CodeViewerModal
        open={codeOpen}
        onClose={() => setCodeOpen(false)}
        reportId={reportId}
        findingId={finding.id}
        filePath={finding.file_path}
        lineNumber={finding.line_number}
        sourceUrl={finding.source_url}
        fallbackSnippet={finding.code_snippet}
        fallbackContext={finding.code_context}
      />
    </motion.div>
  );
};

export default FindingCard;
