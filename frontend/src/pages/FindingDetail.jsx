import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeftIcon,
  DocumentIcon,
  ArrowTopRightOnSquareIcon,
  CodeBracketIcon,
} from "@heroicons/react/24/outline";
import { reportsAPI } from "../services/api";
import { Badge, Button, EmptyState, Skeleton } from "../components/ui/StyleComponents";
import { SeverityBadge } from "../components/reports/ReportBadges";
import { SecretFindingChips } from "../components/reports/SecretFindingChips";
import { LabelControls } from "../components/triage/LabelControls";
import { InvestigatePanel } from "../components/reports/InvestigatePanel";
import { FixTriggerCard } from "../components/reports/FixTriggerCard";
import { JiraIssueCard } from "../components/reports/JiraIssueCard";
import { FixReviewSection } from "../components/reports/FixReviewSection";
import CodeViewerModal from "../components/reports/CodeViewerModal";
import { useLabelFinding } from "../hooks/useLabelFinding";
import { useFixRun } from "../hooks/useFixRun";
import { displayLabel } from "../utils/labels";

const PANEL = "rounded-panel border border-gray-800/80 bg-[#0e1011]";

function findFinding(report, findingId) {
  if (!report) return null;
  const pools = [];
  if (Array.isArray(report.findings)) pools.push(report.findings);
  for (const scanResult of report.scan_results ?? []) {
    if (Array.isArray(scanResult.findings)) pools.push(scanResult.findings);
  }
  for (const pool of pools) {
    const hit = pool.find((f) => f.id === findingId);
    if (hit) return hit;
  }
  return null;
}

function allFindingIds(report) {
  const ids = new Set();
  if (Array.isArray(report?.findings)) {
    for (const finding of report.findings) ids.add(finding.id);
  }
  for (const scanResult of report?.scan_results ?? []) {
    for (const finding of scanResult.findings ?? []) ids.add(finding.id);
  }
  return [...ids];
}

function Section({ title, children }) {
  return (
    <section className={`${PANEL} p-6`}>
      <h2 className="mb-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function FindingDetail() {
  const { reportId, findingId } = useParams();
  const navigate = useNavigate();
  const [codeOpen, setCodeOpen] = useState(false);
  // Prefer the single-finding endpoint (bounded payload for large reports).
  // Fall back to the report detail endpoint for older mocks/clients.
  const hasFindingEndpoint = typeof reportsAPI?.getFinding === "function";

  const findingQuery = useQuery({
    queryKey: ["finding", reportId, findingId],
    queryFn: () => reportsAPI.getFinding(reportId, findingId),
    enabled: hasFindingEndpoint && Boolean(reportId && findingId),
    retry: false,
  });

  const reportQuery = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => reportsAPI.getReport(reportId),
    enabled: !hasFindingEndpoint && Boolean(reportId),
    retry: false,
  });

  const finding = useMemo(
    () =>
      hasFindingEndpoint
        ? (findingQuery.data?.finding ?? null)
        : findFinding(reportQuery.data, findingId),
    [hasFindingEndpoint, findingQuery.data, reportQuery.data, findingId]
  );
  const findingIds = useMemo(
    () =>
      hasFindingEndpoint ? (findingQuery.data?.finding_ids ?? []) : allFindingIds(reportQuery.data),
    [hasFindingEndpoint, findingQuery.data, reportQuery.data]
  );
  const scanId = hasFindingEndpoint ? findingQuery.data?.scan_id : reportQuery.data?.scan_id;
  const projectId = hasFindingEndpoint
    ? findingQuery.data?.project_id
    : reportQuery.data?.project_id;
  const isLoading = hasFindingEndpoint ? findingQuery.isLoading : reportQuery.isLoading;
  const isError = hasFindingEndpoint ? findingQuery.isError : reportQuery.isError;
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId });
  const fix = useFixRun({ scanId, findingId, filePath: finding?.file_path });

  if (isLoading) {
    return (
      <div className="mx-auto max-w-7xl space-y-4 px-4 py-8 sm:px-6 lg:px-8">
        <Skeleton variant="text" className="w-32" />
        <Skeleton variant="title" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-4">
            <Skeleton variant="card" />
            <Skeleton variant="card" />
          </div>
          <Skeleton variant="card" />
        </div>
      </div>
    );
  }

  if (isError || !finding) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16">
        <EmptyState
          icon={<ArrowLeftIcon className="h-10 w-10" />}
          title="Finding not found"
          description="This finding is not part of the selected report."
          action={
            <Button variant="secondary" onClick={() => navigate(`/report/${reportId}`)}>
              Back to report
            </Button>
          }
        />
      </div>
    );
  }

  const cvss = finding.cvss_score;
  const location = finding.file_path
    ? `${finding.file_path}${finding.line_number ? `:${finding.line_number}` : ""}`
    : null;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <Link
        to={`/report/${reportId}`}
        className="inline-flex items-center gap-1.5 rounded text-sm text-gray-500 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Back to report
      </Link>

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-6">
          <div className={`${PANEL} space-y-4 p-6`}>
            <div className="flex flex-wrap items-center gap-2">
              <SeverityBadge severity={finding.severity} />
              <span className="font-mono text-[10px] uppercase tracking-wider text-gray-500">
                {finding.scanner}
              </span>
              <SecretFindingChips finding={finding} />
              {finding.triage_label && (
                <Badge variant="info">Your label: {displayLabel(finding.triage_label)}</Badge>
              )}
            </div>

            <h1 className="break-words font-display text-3xl leading-tight text-white">
              {finding.title}
            </h1>

            <div className="flex flex-wrap gap-x-6 gap-y-2 font-mono text-[11px] text-gray-500">
              {finding.cwe_id && <span>CWE-{finding.cwe_id}</span>}
              {finding.cve_id && <span>{finding.cve_id}</span>}
              {cvss && (
                <span title={cvss.vector_string ?? undefined}>
                  CVSS {cvss.base_score}
                  {cvss.vector_string ? ` (${cvss.vector_string})` : ""}
                </span>
              )}
              {location && (
                <span className="inline-flex flex-wrap items-center gap-1.5 break-all">
                  <DocumentIcon className="h-3.5 w-3.5 flex-shrink-0" />
                  {finding.source_url ? (
                    <>
                      <a
                        href={finding.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        aria-label={`Open ${location} in repository`}
                        title="Open this file and line on the source host"
                        className="inline-flex items-center gap-1 break-all text-left text-gray-400 underline decoration-gray-700 decoration-dotted underline-offset-2 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                      >
                        <span className="break-all">{location}</span>
                        <ArrowTopRightOnSquareIcon className="h-3 w-3 shrink-0" />
                      </a>
                      <button
                        type="button"
                        onClick={() => setCodeOpen(true)}
                        aria-label={`View code for ${location}`}
                        title="View captured code context"
                        className="rounded p-0.5 text-gray-600 transition-colors hover:bg-white/[0.05] hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                      >
                        <CodeBracketIcon className="h-3.5 w-3.5" />
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setCodeOpen(true)}
                      aria-label={`View code for ${location}`}
                      title="Open code context"
                      className="break-all text-left text-gray-400 underline decoration-gray-700 decoration-dotted underline-offset-2 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    >
                      <span className="break-all">{location}</span>
                    </button>
                  )}
                </span>
              )}
            </div>
          </div>

          <Section title="Description">
            <p className="whitespace-pre-line text-sm leading-relaxed text-gray-300">
              {finding.description}
            </p>
          </Section>

          {finding.code_snippet && (
            <Section title="Code context">
              <pre className="overflow-x-auto rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4 font-mono text-xs leading-relaxed text-gray-300">
                <code>{finding.code_snippet}</code>
              </pre>
            </Section>
          )}

          {finding.remediation && (
            <Section title="Remediation">
              <p className="whitespace-pre-line text-sm leading-relaxed text-gray-300">
                {finding.remediation}
              </p>
            </Section>
          )}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-6">
          <div className={`${PANEL} p-4`}>
            <h2 className="font-display text-lg text-white">Triage</h2>
            <p className="mb-3 mt-1 text-xs leading-relaxed text-gray-500">
              Your label is human truth for ML — AI rank stays separate.
            </p>
            <LabelControls
              value={finding.triage_label}
              disabled={isPending}
              onChange={(label) => labelFinding({ findingId, label })}
            />
          </div>
          <InvestigatePanel
            key={`${reportId}:${findingId}`}
            reportId={reportId}
            scanId={scanId}
            findingId={findingId}
            findingIds={findingIds}
            currentLabel={finding.triage_label}
          />
          <FixTriggerCard
            key={`fix:${reportId}:${findingId}`}
            fix={fix}
            scanId={scanId}
            findingId={findingId}
            projectId={projectId}
          />
          <JiraIssueCard
            key={`jira:${reportId}:${findingId}`}
            scanId={scanId}
            findingId={findingId}
          />
        </aside>
      </div>

      <FixReviewSection
        key={`fix:${reportId}:${findingId}`}
        fix={fix}
        scanId={scanId}
        findingId={findingId}
        filePath={finding.file_path}
        projectId={projectId}
      />
      <CodeViewerModal
        open={codeOpen}
        onClose={() => setCodeOpen(false)}
        reportId={reportId}
        findingId={findingId}
        filePath={finding.file_path}
        lineNumber={finding.line_number}
        sourceUrl={finding.source_url}
        fallbackSnippet={finding.code_snippet}
        fallbackContext={finding.code_context}
      />
    </div>
  );
}
