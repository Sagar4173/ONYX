import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import { triageAPI } from "../../services/api";
import toast from "react-hot-toast";
import { Badge, AnimatedCounter } from "../ui/StyleComponents";
import { LabelControls } from "../triage/LabelControls";
import { ShortcutOverlay, KeyboardHintStrip } from "../triage/ShortcutOverlay";
import { useLabelFinding } from "../../hooks/useLabelFinding";
import { useRowSelection } from "../../hooks/useRowSelection";
import { useBulkLabel } from "../../hooks/useBulkLabel";
import { useTriageShortcuts } from "../../hooks/useTriageShortcuts";
import { LABEL_OPTIONS, displayLabel } from "../../utils/labels";

const PRIORITY_COLORS = {
  immediate: {
    bg: "bg-red-500/10",
    text: "text-red-300",
    border: "border-red-500/30",
    bar: "bg-red-500",
  },
  high: {
    bg: "bg-orange-500/10",
    text: "text-orange-300",
    border: "border-orange-500/30",
    bar: "bg-orange-500",
  },
  medium: {
    bg: "bg-brass-500/10",
    text: "text-brass-300",
    border: "border-brass-500/30",
    bar: "bg-brass-400",
  },
  low: {
    bg: "bg-blue-500/10",
    text: "text-blue-300",
    border: "border-blue-500/30",
    bar: "bg-blue-400",
  },
  informational: {
    bg: "bg-gray-500/10",
    text: "text-gray-400",
    border: "border-gray-700",
    bar: "bg-gray-500",
  },
};

const SCORE_COLORS = [
  { threshold: 80, class: "text-red-300 bg-red-500/10 border-red-500/30" },
  { threshold: 60, class: "text-orange-300 bg-orange-500/10 border-orange-500/30" },
  { threshold: 40, class: "text-brass-300 bg-brass-500/10 border-brass-500/30" },
  { threshold: 20, class: "text-blue-300 bg-blue-500/10 border-blue-500/30" },
  { threshold: 0, class: "text-gray-400 bg-gray-500/10 border-gray-700" },
];

function getScoreColor(score) {
  for (const c of SCORE_COLORS) {
    if (score >= c.threshold) return c.class;
  }
  return SCORE_COLORS[SCORE_COLORS.length - 1].class;
}

function ScoreBadge({ score, rank }) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2.5 py-0.5 font-mono text-xs ${getScoreColor(score)}`}
      title={`AI score — rank #${rank}`}
    >
      <AnimatedCounter value={score} decimals={1} />
      <span className="sr-only">AI score</span>
    </span>
  );
}

function BreakdownBar({ label, value, max = 100, color }) {
  const pct = Math.min(100, (value / max) * 100);
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-28 font-mono text-[10px] uppercase tracking-wider text-gray-500">
        {label}
      </span>
      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-gray-800">
        <div
          className={`h-full rounded-full ${color} transition-all duration-300`}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="w-10 text-right font-mono text-[10px] text-gray-400">
        {value.toFixed(1)}
      </span>
    </div>
  );
}

const selectClasses =
  "w-full cursor-pointer rounded-onyx border border-gray-800 bg-[#0b0c0d] px-2.5 py-1.5 text-sm text-gray-200 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30 [&>option]:bg-[#0e1011]";

function ContextEditor({ context, onChange, onRescore, loading }) {
  return (
    <div className="space-y-3">
      <div>
        <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-gray-500">
          Asset Criticality
        </label>
        <select
          value={context.asset_criticality}
          onChange={(e) => onChange({ ...context, asset_criticality: e.target.value })}
          className={selectClasses}
        >
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
          <option value="critical">Critical</option>
        </select>
      </div>
      <div>
        <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-gray-500">
          Data Classification
        </label>
        <select
          value={context.data_classification}
          onChange={(e) => onChange({ ...context, data_classification: e.target.value })}
          className={selectClasses}
        >
          <option value="public">Public</option>
          <option value="internal">Internal</option>
          <option value="confidential">Confidential</option>
          <option value="restricted">Restricted</option>
        </select>
      </div>
      <div>
        <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-gray-500">
          Exposure Level
        </label>
        <select
          value={context.exposure_level}
          onChange={(e) => onChange({ ...context, exposure_level: e.target.value })}
          className={selectClasses}
        >
          <option value="isolated">Isolated</option>
          <option value="internal_network">Internal Network</option>
          <option value="internet_facing">Internet Facing</option>
        </select>
      </div>
      <div>
        <label className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-gray-500">
          Compliance Frameworks
        </label>
        <div className="flex flex-wrap gap-x-3 gap-y-1.5">
          {["PCI_DSS", "GDPR", "HIPAA", "SOC2", "ISO_27001"].map((fw) => (
            <label
              key={fw}
              className="flex items-center gap-1.5 font-mono text-[10px] tracking-wide text-gray-400"
            >
              <input
                type="checkbox"
                checked={context.compliance_frameworks.includes(fw)}
                onChange={(e) => {
                  const next = e.target.checked
                    ? [...context.compliance_frameworks, fw]
                    : context.compliance_frameworks.filter((f) => f !== fw);
                  onChange({ ...context, compliance_frameworks: next });
                }}
                className="h-3.5 w-3.5 rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus:ring-brass-400 focus:ring-offset-0"
              />
              {fw}
            </label>
          ))}
        </div>
      </div>
      <button
        onClick={onRescore}
        disabled={loading}
        className="w-full rounded-onyx bg-brass-400 px-3 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
      >
        {loading ? "Re-scoring..." : "Re-score"}
      </button>
    </div>
  );
}

export default function TriageDashboard({ scanId, reportId = scanId }) {
  const [expandedId, setExpandedId] = useState(null);
  const [cursorId, setCursorId] = useState(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [showContext, setShowContext] = useState(false);
  const [context, setContext] = useState({
    asset_criticality: "medium",
    data_classification: "internal",
    exposure_level: "internal_network",
    compliance_frameworks: [],
  });
  const [rescoreLoading, setRescoreLoading] = useState(false);

  const selection = useRowSelection();
  const { labelFinding, isPending: labelPending } = useLabelFinding({ reportId, scanId });
  const { applyLabels } = useBulkLabel({ reportId, scanId });

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["triage", scanId, context],
    queryFn: () => triageAPI.getTriage(scanId),
    enabled: !!scanId,
  });

  const findings = data?.ranked_findings ?? [];
  const orderedIds = findings.map((f) => f.finding_id);

  const moveCursor = (delta) => {
    if (!orderedIds.length) return;
    setCursorId((prev) => {
      const idx = prev && orderedIds.includes(prev) ? orderedIds.indexOf(prev) : -1;
      const base = idx === -1 ? (delta > 0 ? -1 : orderedIds.length) : idx;
      const next = Math.min(Math.max(base + delta, 0), orderedIds.length - 1);
      return orderedIds[next];
    });
  };

  useTriageShortcuts({
    enabled: !!data && !helpOpen,
    onLabel: (label) => {
      if (!cursorId) {
        toast.error("No row focused — press J first");
        return;
      }
      labelFinding({ findingId: cursorId, label });
    },
    onMove: moveCursor,
    onToggleHelp: () => setHelpOpen((open) => !open),
  });

  useEffect(() => {
    if (!cursorId) return;
    const row = document.getElementById(`triage-row-${cursorId}`);
    row?.scrollIntoView?.({ block: "nearest" });
  }, [cursorId]);

  const handleRescore = async () => {
    setRescoreLoading(true);
    try {
      await triageAPI.rescoreTriage(scanId, context);
      toast.success("Triage re-scored with updated context");
      refetch();
    } catch (err) {
      toast.error("Failed to re-score triage");
    } finally {
      setRescoreLoading(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="h-8 w-8 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="py-20 text-center">
        <p className="text-sm text-red-300">Failed to load triage data</p>
        <button
          onClick={() => refetch()}
          className="mt-2 rounded-onyx border border-brass-500/25 bg-brass-500/[0.06] px-3 py-1 font-mono text-[10px] uppercase tracking-wider text-brass-300 transition-colors hover:bg-brass-500/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!data) return null;

  const { priority_counts: counts, executive_summary: summary, total_findings: total } = data;
  const maxCount = Math.max(...Object.values(counts), 1);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-display text-2xl text-white">Intelligent Triage</h3>
          <p className="mt-1 font-mono text-[10px] uppercase tracking-wider text-gray-600">
            {total} findings ranked by business impact
          </p>
        </div>
        <button
          onClick={() => setShowContext(!showContext)}
          className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1.5 text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
        >
          {showContext ? "Hide Context" : "Business Context"}
        </button>
      </div>

      {summary && (
        <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
          <p className="text-sm leading-relaxed text-gray-300">{summary}</p>
        </div>
      )}

      <div className="flex flex-col gap-6 xl:flex-row">
        <div className="min-w-0 flex-1 space-y-4">
          <div className="rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
            <h4 className="mb-3 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Priority Distribution
            </h4>
            <div className="space-y-1.5">
              {Object.entries(PRIORITY_COLORS).map(([key, colors]) => (
                <div key={key} className="flex items-center gap-2 text-xs">
                  <span className={`h-2 w-2 rounded-full border ${colors.bg} ${colors.border}`} />
                  <span className="w-24 font-mono text-[10px] uppercase tracking-wider text-gray-500">
                    {key}
                  </span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-gray-800">
                    <div
                      className={`h-full rounded-full ${colors.bar} transition-all`}
                      style={{ width: `${((counts[key] || 0) / maxCount) * 100}%` }}
                    />
                  </div>
                  <span className="w-6 text-right font-mono text-[10px] text-gray-400">
                    {counts[key] || 0}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {findings.length === 0 ? (
            <p className="py-8 text-center text-sm text-gray-500">No findings to display.</p>
          ) : (
            <div className="space-y-2">
              {selection.count > 0 && (
                <div
                  role="group"
                  aria-label="Bulk label actions"
                  className="flex flex-wrap items-center gap-2 rounded-onyx border border-brass-500/25 bg-[#111314] p-3"
                >
                  <span className="mr-1 font-mono text-[10px] uppercase tracking-wider text-brass-300">
                    {selection.count} selected
                  </span>
                  {LABEL_OPTIONS.map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-1.5 text-xs text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                      onClick={async () => {
                        await applyLabels([...selection.selectedIds], option.value);
                        selection.clear();
                      }}
                    >
                      {option.label}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="rounded-onyx px-2 py-1.5 text-xs text-gray-500 transition-colors hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                    onClick={selection.clear}
                  >
                    Clear
                  </button>
                </div>
              )}

              {findings.map((f, idx) => {
                const pc =
                  PRIORITY_COLORS[f.priority.toLowerCase()] || PRIORITY_COLORS.informational;
                const isExpanded = expandedId === f.finding_id;
                const isCursor = cursorId === f.finding_id;
                return (
                  <motion.div
                    layout
                    key={f.finding_id}
                    id={`triage-row-${f.finding_id}`}
                    onClick={(e) => {
                      if (e.target.closest("a, button, input, label")) return;
                      setExpandedId(isExpanded ? null : f.finding_id);
                      setCursorId(f.finding_id);
                    }}
                    className={`overflow-hidden rounded-onyx border bg-[#0e1011] transition-colors hover:border-gray-700 ${
                      isCursor
                        ? "border-brass-500/40 ring-1 ring-brass-400/30"
                        : "border-gray-800/80"
                    }`}
                  >
                    <div className="flex items-center gap-3 p-3">
                      <input
                        type="checkbox"
                        aria-label={`Select ${f.title}`}
                        checked={selection.isSelected(f.finding_id)}
                        readOnly
                        onClick={(e) => {
                          e.stopPropagation();
                          selection.toggle(f.finding_id, { shift: e.shiftKey, orderedIds });
                        }}
                        className="h-4 w-4 rounded border-gray-700 bg-[#0b0c0d] accent-brass-400 focus-visible:ring-2 focus-visible:ring-brass-400/40 focus-visible:ring-offset-0"
                      />

                      <span className="w-5 shrink-0 font-mono text-[10px] text-gray-600">
                        #{idx + 1}
                        <span className="sr-only"> AI rank</span>
                      </span>

                      <ScoreBadge score={f.composite_score} rank={idx + 1} />

                      <span
                        className={`shrink-0 rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider ${pc.bg} ${pc.text} ${pc.border}`}
                      >
                        {f.priority}
                      </span>

                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm text-white">
                          <Link
                            to={`/report/${reportId}/finding/${f.finding_id}`}
                            className="transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                            onClick={(e) => e.stopPropagation()}
                          >
                            {f.title}
                          </Link>
                        </p>
                        <p className="truncate font-mono text-[10px] text-gray-600">
                          {f.file_path}
                        </p>
                      </div>

                      {f.triage_label && (
                        <Badge variant="info" className="shrink-0">
                          Your label: {displayLabel(f.triage_label)}
                        </Badge>
                      )}

                      {f.sla_deadline && (
                        <span className="shrink-0 font-mono text-[10px] text-gray-600">
                          SLA: {f.sla_deadline}
                        </span>
                      )}

                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        aria-label={`${isExpanded ? "Collapse" : "Expand"} details for ${f.title}`}
                        onClick={() => {
                          setExpandedId(isExpanded ? null : f.finding_id);
                          setCursorId(f.finding_id);
                        }}
                        className="shrink-0 rounded-onyx p-1 text-gray-500 transition-colors hover:bg-white/[0.04] hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                      >
                        <svg
                          className={`h-4 w-4 transition-transform ${isExpanded ? "rotate-180" : ""}`}
                          fill="none"
                          viewBox="0 0 24 24"
                          stroke="currentColor"
                        >
                          <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="M19 9l-7 7-7-7"
                          />
                        </svg>
                      </button>
                    </div>

                    {isExpanded && (
                      <div className="space-y-4 border-t border-gray-800/80 bg-[#0b0c0d] px-4 py-4">
                        <div className="space-y-1.5">
                          <h5 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                            Score Breakdown
                          </h5>
                          <BreakdownBar
                            label="Severity"
                            value={f.score_breakdown.severity}
                            color="bg-red-500"
                          />
                          <BreakdownBar
                            label="CVSS"
                            value={f.score_breakdown.cvss}
                            color="bg-bronze-500"
                          />
                          <BreakdownBar
                            label="Exploitability"
                            value={f.score_breakdown.exploitability}
                            color="bg-orange-500"
                          />
                          <BreakdownBar
                            label="Business Impact"
                            value={f.score_breakdown.business_impact}
                            color="bg-blue-500"
                          />
                          <BreakdownBar
                            label="Compliance Risk"
                            value={f.score_breakdown.compliance_risk}
                            color="bg-green-500"
                          />
                          <BreakdownBar
                            label="EPSS"
                            value={f.score_breakdown.epss}
                            color="bg-brass-400"
                          />
                          <BreakdownBar
                            label="FP Adjustment"
                            value={f.score_breakdown.false_positive_adjustment * 100}
                            max={100}
                            color="bg-gray-500"
                          />
                        </div>
                        {f.ai_triage_summary && (
                          <div>
                            <h5 className="mb-1 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                              AI Triage Summary
                            </h5>
                            <p className="text-sm leading-relaxed text-gray-300">
                              {f.ai_triage_summary}
                            </p>
                          </div>
                        )}
                        <div>
                          <h5 className="mb-2 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                            Your label (human truth)
                          </h5>
                          <LabelControls
                            value={f.triage_label}
                            disabled={labelPending}
                            onChange={(label) => labelFinding({ findingId: f.finding_id, label })}
                          />
                        </div>
                      </div>
                    )}
                  </motion.div>
                );
              })}
            </div>
          )}
        </div>

        {showContext && (
          <div className="w-full shrink-0 xl:w-72">
            <div className="sticky top-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4">
              <h4 className="mb-4 font-display text-lg text-white">Business Context</h4>
              <ContextEditor
                context={context}
                onChange={setContext}
                onRescore={handleRescore}
                loading={rescoreLoading}
              />
            </div>
          </div>
        )}
      </div>

      <ShortcutOverlay isOpen={helpOpen} onClose={() => setHelpOpen(false)} />
      <KeyboardHintStrip />
    </div>
  );
}
