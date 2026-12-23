import { useState, useRef, useEffect } from "react";
import { useParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { generateViewPDF } from "../../utils/pdfReportGenerator";
import { reportsAPI, utils } from "../../services/api";
import toast from "react-hot-toast";
import { motion } from "framer-motion";
import {
  ArrowLeftIcon,
  ExclamationTriangleIcon,
  ShieldCheckIcon,
  ClockIcon,
  CodeBracketIcon,
  ArrowPathIcon,
  CheckCircleIcon,
  ChartBarIcon,
  ChatBubbleLeftRightIcon,
  CpuChipIcon,
  DocumentTextIcon,
  SparklesIcon,
  ArrowsUpDownIcon,
} from "@heroicons/react/24/outline";
import { PageContainer, PageHeader, LoadingState, ErrorState } from "../../layouts";
import ParticleBackground from "../projects/ParticleBackground";
import { ComplianceMapping } from "./ComplianceMapping";
import { ReportCharts } from "./ReportCharts";
import { ExportDropdown } from "./ReportExport";
import { AISection } from "./AISection";
import { AIChatPanel } from "./AIChatPanel";
import { StatusBadge } from "./ReportBadges";
import SecretDetectionSummary from "./SecretDetectionSummary";
import FindingCard from "./FindingCard";
import ScannerResultCard from "./ScannerResultCard";
import ScanComparison from "../security/ScanComparison";
import TriageDashboard from "./TriageDashboard";
import { COMPLIANCE_STANDARDS, mapFindingToCompliance } from "../../utils/complianceMapping";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import { useTriageShortcuts } from "../../hooks/useTriageShortcuts";
import { ShortcutOverlay, KeyboardHintStrip } from "../triage/ShortcutOverlay";

const TABS = [
  { id: "overview", name: "Overview", icon: ChartBarIcon },
  { id: "findings", name: "Findings", icon: ShieldCheckIcon },
  { id: "ai-analysis", name: "AI Analysis", icon: SparklesIcon },
  { id: "compliance", name: "Compliance", icon: DocumentTextIcon },
  { id: "scanners", name: "Scanners", icon: CpuChipIcon },
  { id: "ai-chat", name: "AI Chat", icon: ChatBubbleLeftRightIcon },
  { id: "compare", name: "Compare", icon: ArrowsUpDownIcon },
  { id: "triage", name: "Triage", icon: ChartBarIcon },
];

const SEVERITY_PILLS = [
  { value: "all", label: "All", color: "border-brass-500/40 bg-brass-500/10 text-brass-300" },
  { value: "critical", label: "Critical", color: "border-red-500/30 bg-red-500/10 text-red-300" },
  { value: "high", label: "High", color: "border-orange-500/30 bg-orange-500/10 text-orange-300" },
  {
    value: "medium",
    label: "Medium",
    color: "border-brass-500/30 bg-brass-500/10 text-brass-300",
  },
  { value: "low", label: "Low", color: "border-blue-500/30 bg-blue-500/10 text-blue-300" },
];

const tabAnim = { hidden: { opacity: 0, y: -5 }, show: { opacity: 1, y: 0 } };

const ReportDetails = () => {
  const { reportId } = useParams();
  const reportRef = useRef();
  const [activeTab, setActiveTab] = useState("overview");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [isGenerating, setIsGenerating] = useState(false);
  const [selectedStandards, setSelectedStandards] = useState(["OWASP", "NIST"]);

  const isValidReportId = reportId && reportId !== "undefined" && reportId !== "null";

  const {
    data: report,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["report", reportId],
    queryFn: () => reportsAPI.getReport(reportId),
    enabled: isValidReportId,
    retry: false,
  });

  const {
    data: aiAnalysis,
    isLoading: aiLoading,
    error: aiError,
  } = useQuery({
    queryKey: ["ai-analysis", reportId],
    queryFn: () => reportsAPI.getAIAnalysis(reportId),
    enabled: isValidReportId && !!report,
    retry: false,
  });

  const [focusIndex, setFocusIndex] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const { labelFinding } = useLabelFinding({
    reportId,
    scanId: report?.scan_id,
  });

  const getFilteredFindings = () => {
    let allFindings = [];
    if (report.findings) allFindings = allFindings.concat(report.findings);
    else if (report.scan_results)
      report.scan_results.forEach((sr) => {
        if (sr.findings) allFindings = allFindings.concat(sr.findings);
      });
    return severityFilter === "all"
      ? allFindings
      : allFindings.filter((f) => f.severity === severityFilter);
  };

  const filteredFindings = report ? getFilteredFindings() : [];

  const moveFocus = (delta) => {
    setFocusIndex((prev) => {
      const last = filteredFindings.length - 1;
      if (last < 0) return null;
      if (prev === null || prev === undefined) return delta > 0 ? 0 : last;
      return Math.min(Math.max(prev + delta, 0), last);
    });
  };

  useTriageShortcuts({
    enabled: activeTab === "findings" && !!report && !helpOpen,
    onLabel: (label) => {
      if (focusIndex === null || !filteredFindings[focusIndex]) {
        toast.error("No finding focused — press J first");
        return;
      }
      const target = filteredFindings[focusIndex];
      labelFinding({ findingId: target.id, label });
    },
    onMove: moveFocus,
    onToggleHelp: () => setHelpOpen((open) => !open),
  });

  useEffect(() => {
    if (focusIndex === null || activeTab !== "findings") return;
    const card = document.querySelectorAll("[data-finding-card]")[focusIndex];
    card?.scrollIntoView?.({ block: "nearest" });
  }, [focusIndex, activeTab]);

  const handleGenerateViewPDF = async () => {
    await generateViewPDF({ report, aiAnalysis, reportId, setIsGenerating, toast });
  };

  if (!isValidReportId) {
    return (
      <div className="min-h-screen bg-[#0b0c0d] p-4 sm:p-6 lg:p-8">
        <div className="mx-auto max-w-7xl">
          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-8 text-center">
            <ExclamationTriangleIcon className="mx-auto mb-4 h-14 w-14 text-amber-300" />
            <h2 className="mb-2 font-display text-2xl text-white">Invalid Report ID</h2>
            <p className="mb-6 text-sm text-gray-500">
              The report ID is missing or invalid. Please select a valid report.
            </p>
            <Link
              to="/"
              className="inline-flex items-center rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
            >
              <ArrowLeftIcon className="mr-2 h-4 w-4" /> Back to Dashboard
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (isLoading) return <LoadingState message="Loading report..." cards={3} />;

  if (isError || !report) {
    return (
      <ErrorState
        title="Report Not Found"
        message={error?.message || "The requested report could not be found."}
        onRetry={refetch}
      />
    );
  }

  const totalFindings =
    report.findings?.length ||
    report.scan_results?.reduce((a, sr) => a + (sr.findings?.length || 0), 0) ||
    0;
  const hasAiAnalysis = !!aiAnalysis;
  const incompleteReasons = [
    ...new Set(
      [
        ...(Array.isArray(report.metadata?.failed_tools) ? report.metadata.failed_tools : []),
        ...(Array.isArray(report.metadata?.failed_stages) ? report.metadata.failed_stages : []),
      ].filter(Boolean)
    ),
  ];

  return (
    <div className="relative min-h-screen">
      <ParticleBackground />
      <PageContainer>
        <div className="max-w-7xl mx-auto print:max-w-none relative z-10">
          <div className="no-print">
            <PageHeader
              title="Security Scan Report"
              description={report.project_name}
              icon={DocumentTextIcon}
              breadcrumb={["Reports", report.project_name]}
              actions={
                <div className="flex items-center gap-2">
                  <ExportDropdown
                    reportId={reportId}
                    onGeneratePDF={handleGenerateViewPDF}
                    isGenerating={isGenerating}
                  />
                  <button
                    onClick={handleGenerateViewPDF}
                    disabled={isGenerating}
                    className="inline-flex items-center rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                  >
                    {isGenerating ? (
                      <ArrowPathIcon className="mr-2 h-4 w-4 animate-spin" />
                    ) : (
                      <DocumentTextIcon className="mr-2 h-4 w-4" />
                    )}
                    {isGenerating ? "Generating..." : "Download PDF"}
                  </button>
                </div>
              }
            />
          </div>

          <div className="hidden print:mb-8 print:block print:border-b-2 print:border-brass-600 print:pb-4">
            <div className="print:text-center">
              <h1 className="print:mb-2 print:text-2xl print:font-bold print:text-brass-800">
                ONYX Security Report
              </h1>
              <p className="print:text-gray-600 print:text-sm">
                Security Analysis Report for {report.project_name}
              </p>
              <p className="print:text-gray-500 print:text-xs print:mt-1">
                Generated:{" "}
                {new Date().toLocaleDateString("en-US", {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}{" "}
                | Report ID: {reportId}
              </p>
            </div>
          </div>

          <div ref={reportRef} className="print:bg-white">
            <div className="mb-8 rounded-panel border border-gray-800/80 bg-[#0e1011] p-5 print:border print:border-gray-200 print:bg-white print:shadow-none">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="flex flex-wrap items-center gap-4 text-xs text-gray-500 print:text-gray-600">
                  <div className="flex items-center gap-1.5">
                    <ClockIcon className="h-3.5 w-3.5" /> {utils.formatDate(report.created_at)}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <CodeBracketIcon className="h-3.5 w-3.5" />{" "}
                    {report.git_metadata?.repository_url}
                  </div>
                  <span className="rounded border border-gray-800 bg-[#0b0c0d] px-2 py-0.5 font-mono text-[10px] text-gray-500 print:bg-gray-200 print:text-gray-700">
                    {report.git_metadata?.branch || "main"}
                  </span>
                </div>
                <div className="text-right">
                  <StatusBadge status={report.status} />
                  <div className="mt-1.5 font-mono text-[10px] uppercase tracking-wider text-gray-600 print:text-gray-600">
                    Scan {report.scan_id}
                  </div>
                  {report.duration_seconds && (
                    <div className="font-mono text-[10px] text-gray-600 print:text-gray-600">
                      {Math.round(report.duration_seconds)}s duration
                    </div>
                  )}
                </div>
              </div>
            </div>

            {report.status === "partial" && (
              <div className="mb-8 rounded-panel border border-amber-500/30 bg-amber-500/[0.07] p-4 print:border-amber-600 print:bg-amber-50">
                <div className="flex items-start gap-3">
                  <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 flex-shrink-0 text-amber-300 print:text-amber-700" />
                  <div className="min-w-0">
                    <p className="font-mono text-[10px] uppercase tracking-eyebrow text-amber-300 print:text-amber-800">
                      Partial scan
                    </p>
                    <p className="mt-1 text-sm text-amber-100 print:text-gray-800">
                      Some scanners failed, so these findings may be incomplete.
                    </p>
                    {incompleteReasons.length > 0 && (
                      <p className="mt-1 break-words text-xs text-amber-200/80 print:text-gray-700">
                        Incomplete coverage: {incompleteReasons.join(", ")}
                      </p>
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="no-print mb-8">
              <div className="overflow-hidden rounded-panel border border-gray-800/80 bg-[#0e1011]">
                <nav className="flex overflow-x-auto">
                  {TABS.map((tab) => {
                    const Icon = tab.icon;
                    const count =
                      tab.id === "findings"
                        ? totalFindings
                        : tab.id === "ai-analysis" && hasAiAnalysis
                          ? 1
                          : null;
                    return (
                      <button
                        key={tab.id}
                        onClick={() => setActiveTab(tab.id)}
                        className={`relative flex items-center whitespace-nowrap border-b-2 px-4 py-3 text-sm transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brass-400/40 ${
                          activeTab === tab.id
                            ? "border-brass-400 text-brass-300"
                            : "border-transparent text-gray-500 hover:text-gray-200"
                        }`}
                      >
                        <Icon className="mr-2 h-4 w-4" /> {tab.name}
                        {count != null && (
                          <span
                            className={`ml-2 rounded px-1.5 py-0.5 font-mono text-[9px] ${
                              activeTab === tab.id
                                ? "bg-brass-400/10 text-brass-300"
                                : "bg-gray-800/60 text-gray-500"
                            }`}
                          >
                            {count}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </nav>
              </div>
            </div>

            <div className="space-y-8">
              {activeTab === "overview" && (
                <motion.div
                  variants={tabAnim}
                  initial="hidden"
                  animate="show"
                  className="space-y-6"
                >
                  <ReportCharts report={report} />

                  {aiAnalysis && (
                    <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
                      <p className="eyebrow">AI assessment</p>
                      <h3 className="mb-4 mt-1 flex items-center font-display text-xl text-white">
                        <SparklesIcon className="mr-2 h-5 w-5 text-brass-400" />
                        AI Risk Assessment
                      </h3>
                      <div className="prose prose-invert max-w-none">
                        <p className="text-sm leading-relaxed text-gray-400">
                          {aiAnalysis.executive_summary}
                        </p>
                        {aiAnalysis.risk_assessment && (
                          <div className="mt-4 rounded-onyx border border-brass-500/20 bg-brass-500/[0.05] p-4">
                            <p className="text-sm text-brass-200/90">
                              {aiAnalysis.risk_assessment}
                            </p>
                          </div>
                        )}
                      </div>
                    </div>
                  )}

                  {report.scan_results && (
                    <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-6">
                      <p className="eyebrow">Execution</p>
                      <h3 className="mb-4 mt-1 font-display text-xl text-white">Scanner Results</h3>
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                        {report.scan_results.map((sr, i) => (
                          <div
                            key={sr.scanner || i}
                            className="rounded-onyx border border-gray-800/70 bg-[#0b0c0d] p-4"
                          >
                            <div className="mb-2 flex items-center justify-between gap-2">
                              <span className="font-mono text-xs uppercase tracking-wider text-gray-300">
                                {sr.scanner}
                              </span>
                              <StatusBadge status={sr.status} />
                            </div>
                            <div className="space-y-1 font-mono text-[10px] uppercase tracking-wider text-gray-600">
                              <div>Findings: {sr.findings_count || 0}</div>
                              {sr.duration_seconds && (
                                <div>Duration: {Math.round(sr.duration_seconds)}s</div>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </motion.div>
              )}

              {activeTab === "findings" && (
                <motion.div
                  variants={tabAnim}
                  initial="hidden"
                  animate="show"
                  className="space-y-6"
                >
                  <SecretDetectionSummary filteredFindings={filteredFindings} />

                  <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <h3 className="font-display text-xl text-white">Security Findings</h3>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {SEVERITY_PILLS.map((pill) => (
                          <button
                            key={pill.value}
                            onClick={() => setSeverityFilter(pill.value)}
                            className={`rounded-onyx border px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40 ${
                              severityFilter === pill.value
                                ? pill.color || "border-brass-500/40 bg-brass-500/10 text-brass-300"
                                : "border-transparent text-gray-500 hover:bg-white/[0.03] hover:text-gray-200"
                            }`}
                          >
                            {pill.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>

                  <motion.div
                    className="space-y-4"
                    initial="hidden"
                    animate="show"
                    variants={{
                      hidden: {},
                      show: { transition: { staggerChildren: 0.04 } },
                    }}
                  >
                    {filteredFindings.length > 0 ? (
                      filteredFindings.map((finding, i) => (
                        <motion.div
                          key={finding.id || i}
                          variants={{
                            hidden: { opacity: 0, x: -10 },
                            show: { opacity: 1, x: 0 },
                          }}
                        >
                          <FindingCard
                            finding={finding}
                            index={i}
                            reportId={reportId}
                            scanId={report.scan_id}
                            focused={focusIndex === i}
                            onSelect={() => setFocusIndex(i)}
                          />
                        </motion.div>
                      ))
                    ) : (
                      <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-8 text-center">
                        <CheckCircleIcon className="mx-auto mb-4 h-12 w-12 text-green-400" />
                        <h3 className="mb-2 font-display text-xl text-white">No Findings</h3>
                        <p className="text-sm text-gray-500">
                          {severityFilter === "all"
                            ? "No security findings were detected in this scan."
                            : `No ${severityFilter} severity findings found.`}
                        </p>
                      </div>
                    )}
                  </motion.div>

                  <KeyboardHintStrip />
                  <ShortcutOverlay isOpen={helpOpen} onClose={() => setHelpOpen(false)} />
                </motion.div>
              )}

              {activeTab === "ai-analysis" && (
                <AISection aiAnalysis={aiAnalysis} aiLoading={aiLoading} aiError={aiError} />
              )}

              {activeTab === "ai-chat" && <AIChatPanel scanId={report.scan_id} />}

              {activeTab === "scanners" && (
                <motion.div
                  className="space-y-6"
                  initial="hidden"
                  animate="show"
                  variants={{
                    hidden: {},
                    show: { transition: { staggerChildren: 0.06 } },
                  }}
                >
                  {report.scan_results && report.scan_results.length > 0 ? (
                    report.scan_results.map((sr, i) => (
                      <ScannerResultCard key={sr.scanner || i} scanResult={sr} index={i} />
                    ))
                  ) : (
                    <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-8 text-center">
                      <CpuChipIcon className="mx-auto mb-4 h-12 w-12 text-gray-600" />
                      <h3 className="mb-2 font-display text-xl text-white">No Scanner Results</h3>
                      <p className="text-sm text-gray-500">
                        No detailed scanner results are available for this report.
                      </p>
                    </div>
                  )}
                </motion.div>
              )}

              {activeTab === "compare" && <ScanComparison projectName={report.project_name} />}

              {activeTab === "triage" && (
                <TriageDashboard scanId={report.scan_id} reportId={reportId} />
              )}

              {activeTab === "compliance" && (
                <ComplianceMapping
                  COMPLIANCE_STANDARDS={COMPLIANCE_STANDARDS}
                  selectedStandards={selectedStandards}
                  onToggleStandard={(std) => {
                    setSelectedStandards((prev) =>
                      prev.includes(std) ? prev.filter((s) => s !== std) : [...prev, std]
                    );
                  }}
                  getFilteredFindings={getFilteredFindings}
                  mapFindingToCompliance={mapFindingToCompliance}
                />
              )}
            </div>
          </div>
        </div>
      </PageContainer>
    </div>
  );
};

export default ReportDetails;
