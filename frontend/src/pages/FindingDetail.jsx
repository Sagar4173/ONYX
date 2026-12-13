import { useMemo } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftIcon } from "@heroicons/react/24/outline";
import { reportsAPI } from "../services/api";
import { Badge, Button, EmptyState, Skeleton } from "../components/ui/StyleComponents";
import { SeverityBadge } from "../components/reports/ReportBadges";
import { SecretFindingChips } from "../components/reports/SecretFindingChips";
import { LabelControls } from "../components/triage/LabelControls";
import { InvestigatePanel } from "../components/reports/InvestigatePanel";
import { FixTriggerCard } from "../components/reports/FixTriggerCard";
import { JiraIssueCard } from "../components/reports/JiraIssueCard";
import { FixReviewSection } from "../components/reports/FixReviewSection";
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

  const {
    data: report,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => reportsAPI.getReport(reportId),
    retry: false,
  });

  const finding = useMemo(() => findFinding(report, findingId), [report, findingId]);
  const findingIds = useMemo(() => allFindingIds(report), [report]);
  const { labelFinding, isPending } = useLabelFinding({ reportId, scanId: report?.scan_id });
  const fix = useFixRun({ scanId: report?.scan_id, findingId, filePath: finding?.file_path });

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
              {location && <span className="break-all">{location}</span>}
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
            scanId={report.scan_id}
            findingId={findingId}
            findingIds={findingIds}
            currentLabel={finding.triage_label}
          />
          <FixTriggerCard
            key={`fix:${reportId}:${findingId}`}
            fix={fix}
            scanId={report.scan_id}
            findingId={findingId}
          />
          <JiraIssueCard
            key={`jira:${reportId}:${findingId}`}
            scanId={report.scan_id}
            findingId={findingId}
          />
        </aside>
      </div>

      <FixReviewSection
        key={`fix:${reportId}:${findingId}`}
        fix={fix}
        scanId={report.scan_id}
        findingId={findingId}
        filePath={finding.file_path}
      />
    </div>
  );
}
