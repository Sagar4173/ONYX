import { Fragment } from "react";
import {
  ShieldCheckIcon,
  CodeBracketIcon,
  BeakerIcon,
  SparklesIcon,
  CheckIcon,
  XMarkIcon,
  ExclamationTriangleIcon,
  MinusIcon,
} from "@heroicons/react/24/outline";

const TERMINAL_STATUSES = new Set(["completed", "partial", "failed", "cancelled"]);

const PIPELINE_STAGES = [
  { key: "initialize", label: "Initialize", icon: SparklesIcon },
  { key: "clone", label: "Clone", icon: CodeBracketIcon },
  { key: "scan", label: "Scan", icon: ShieldCheckIcon },
  { key: "report", label: "Report", icon: BeakerIcon },
];

const STATUS_META = {
  pending: {
    label: "Pending",
    tone: "border-amber-500/30 bg-amber-500/[0.08] text-amber-300",
  },
  queued: {
    label: "Pending",
    tone: "border-amber-500/30 bg-amber-500/[0.08] text-amber-300",
  },
  started: {
    label: "Scanning",
    tone: "border-brass-500/30 bg-brass-500/[0.08] text-brass-300",
  },
  running: {
    label: "Scanning",
    tone: "border-brass-500/30 bg-brass-500/[0.08] text-brass-300",
  },
  in_progress: {
    label: "Scanning",
    tone: "border-brass-500/30 bg-brass-500/[0.08] text-brass-300",
  },
  completed: {
    label: "Completed",
    tone: "border-green-500/30 bg-green-500/10 text-green-300",
  },
  partial: {
    label: "Partial",
    tone: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  },
  failed: {
    label: "Failed",
    tone: "border-red-500/30 bg-red-500/10 text-red-300",
  },
  cancelled: {
    label: "Cancelled",
    tone: "border-gray-700 bg-gray-800/40 text-gray-400",
  },
};

const STAGE_STYLES = {
  complete: {
    frame: "border-green-500/50 bg-green-500/10 text-green-300",
    label: "text-green-400",
    glyph: CheckIcon,
  },
  active: {
    frame: "border-brass-400/70 bg-brass-400/10 text-brass-300",
    label: "text-brass-300",
  },
  partial: {
    frame: "border-amber-500/50 bg-amber-500/10 text-amber-300",
    label: "text-amber-300",
    glyph: ExclamationTriangleIcon,
  },
  failed: {
    frame: "border-red-500/50 bg-red-500/10 text-red-300",
    label: "text-red-300",
    glyph: XMarkIcon,
  },
  cancelled: {
    frame: "border-gray-700 bg-gray-800/40 text-gray-400",
    label: "text-gray-500",
    glyph: MinusIcon,
  },
  skipped: {
    frame: "border-gray-800/80 bg-[#0b0c0d] text-gray-600",
    label: "text-gray-600",
  },
  pending: {
    frame: "border-gray-800 bg-[#0b0c0d] text-gray-600",
    label: "text-gray-600",
  },
};

const SCANNER_STYLES = {
  completed: {
    label: "Completed",
    frame: "border-green-500/20 bg-green-500/[0.04]",
    dot: "bg-green-400",
    text: "text-green-300",
  },
  running: {
    label: "Running",
    frame: "border-brass-500/30 bg-brass-500/[0.06]",
    dot: "bg-brass-400 animate-pulse",
    text: "text-brass-300",
  },
  failed: {
    label: "Failed",
    frame: "border-red-500/25 bg-red-500/[0.05]",
    dot: "bg-red-400",
    text: "text-red-300",
  },
  skipped: {
    label: "Skipped",
    frame: "border-gray-800 bg-[#0b0c0d]",
    dot: "bg-gray-600",
    text: "text-gray-500",
  },
  pending: {
    label: "Queued",
    frame: "border-gray-800 bg-[#0b0c0d]",
    dot: "bg-gray-700",
    text: "text-gray-500",
  },
};

const clampProgress = (value) => {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return 0;
  return Math.max(0, Math.min(100, Math.round(numeric)));
};

const cleanText = (value) => (typeof value === "string" ? value.trim() : "");

const sameMessage = (first, second) => {
  const normalize = (value) =>
    cleanText(value)
      .replace(/(?:\.{2,}|…)$/, "")
      .trim()
      .toLowerCase();
  return normalize(first) === normalize(second);
};

const resolveStatus = (scan) => {
  const raw = cleanText(scan?.status).toLowerCase() || "running";
  if (scan?.is_cancelled) return "cancelled";
  if (raw === "failed" && cleanText(scan?.error_message) === "Scan cancelled by user") {
    return "cancelled";
  }
  if (raw === "failed" && scan?.scan_state?.phase === "cancelled") {
    return "cancelled";
  }
  if (raw === "started" || raw === "in_progress") return "running";
  return raw;
};

const phaseToStageIndex = (phase) => {
  switch (phase) {
    case "initializing":
      return 0;
    case "cloning":
      return 1;
    case "scanning":
      return 2;
    case "finalizing":
    case "processing":
      return 3;
    default:
      return null;
  }
};

const stageIndexFromProgress = (progress) => {
  if (progress < 10) return 0;
  if (progress < 20) return 1;
  if (progress < 78) return 2;
  return 3;
};

const derivePhase = ({ scanStatePhase, status, progress }) => {
  const explicitPhase = cleanText(scanStatePhase).toLowerCase();
  if (explicitPhase) return explicitPhase;
  if (TERMINAL_STATUSES.has(status)) return status;
  if (status === "pending" || status === "queued") return "initializing";
  const index = stageIndexFromProgress(progress);
  return index === 3 ? "processing" : ["initializing", "cloning", "scanning"][index];
};

const deriveStageStates = ({ phase, status, progress }) => {
  const terminal = TERMINAL_STATUSES.has(status)
    ? status
    : TERMINAL_STATUSES.has(phase)
      ? phase
      : null;

  if (terminal === "completed") {
    return PIPELINE_STAGES.map(() => "complete");
  }
  if (terminal === "partial") {
    return PIPELINE_STAGES.map((_, index) => (index === 2 ? "partial" : "complete"));
  }
  if (terminal === "failed" || terminal === "cancelled") {
    const stoppedAt = stageIndexFromProgress(progress);
    return PIPELINE_STAGES.map((_, index) => {
      if (index < stoppedAt) return "complete";
      if (index === stoppedAt) return terminal;
      return "skipped";
    });
  }

  if (status === "pending" || status === "queued") {
    return PIPELINE_STAGES.map(() => "pending");
  }

  const activeIndex = phaseToStageIndex(phase) ?? stageIndexFromProgress(progress);
  return PIPELINE_STAGES.map((_, index) => {
    if (index < activeIndex) return "complete";
    if (index === activeIndex) return "active";
    return "pending";
  });
};

const StageNode = ({ stage, state }) => {
  const style = STAGE_STYLES[state] || STAGE_STYLES.pending;
  const Glyph = style.glyph || stage.icon;

  return (
    <div
      role="listitem"
      aria-label={`${stage.label}: ${state}`}
      className="flex w-16 shrink-0 flex-col items-center"
    >
      <div
        className={`relative flex h-11 w-11 items-center justify-center rounded-onyx border transition-colors ${style.frame}`}
      >
        <Glyph className="h-5 w-5" />
        {state === "active" && (
          <span className="absolute -right-1 -top-1 h-2 w-2 animate-pulse rounded-full bg-brass-400" />
        )}
      </div>
      <span className={`mt-2.5 font-mono text-[9px] uppercase tracking-wider ${style.label}`}>
        {stage.label}
      </span>
    </div>
  );
};

const connectorTone = (previousState) => {
  switch (previousState) {
    case "complete":
      return "bg-brass-400/70";
    case "active":
      return "bg-gradient-to-r from-brass-400/70 to-brass-400/20";
    case "partial":
      return "bg-amber-400/60";
    case "failed":
      return "bg-red-500/50";
    case "cancelled":
      return "bg-gray-700";
    default:
      return "bg-gray-800";
  }
};

const ScanPipeline = ({
  liveScanData,
  scanProgress,
  activeScan,
  projectName,
  embedded = false,
}) => {
  const scan = activeScan ?? liveScanData?.activeScan;
  if (!scan) return null;

  const name = projectName ?? scan.project_name ?? "Repository";
  const status = resolveStatus(scan);
  const isTerminal = TERMINAL_STATUSES.has(status);
  const progressCandidates = [
    scanProgress,
    liveScanData?.scanProgress,
    scan.progress,
    scan.scan_state?.progress,
  ]
    .map((value) => Number(value))
    .filter((value) => Number.isFinite(value));
  const rawProgress = progressCandidates.length ? Math.max(...progressCandidates) : 0;
  const progress =
    status === "completed" || status === "partial" ? 100 : clampProgress(rawProgress);

  const scanState = scan.scan_state && typeof scan.scan_state === "object" ? scan.scan_state : null;
  const stateMessage = cleanText(scanState?.message);
  const errorMessage = cleanText(scan?.error_message);
  const phase = derivePhase({
    scanStatePhase: scanState?.phase,
    status,
    progress,
  });
  const stageStates = deriveStageStates({ phase, status, progress });
  const statusMeta = STATUS_META[status] || STATUS_META.running;

  const scanners = Array.isArray(scanState?.scanners)
    ? scanState.scanners
        .filter(
          (entry) =>
            entry &&
            typeof entry === "object" &&
            typeof entry.name === "string" &&
            entry.name.trim()
        )
        .slice(0, 64)
        .map((entry) => ({
          ...entry,
          name: entry.name.trim(),
          state: SCANNER_STYLES[entry.state] ? entry.state : "pending",
        }))
    : [];

  const counts = scanners.reduce(
    (accumulator, scanner) => {
      accumulator[scanner.state] = (accumulator[scanner.state] || 0) + 1;
      return accumulator;
    },
    { pending: 0, running: 0, completed: 0, failed: 0, skipped: 0 }
  );

  const activeScanner = cleanText(scan.current_scanner || scanState?.current_scanner);
  const requestedTypes = Array.isArray(scan.scan_types)
    ? scan.scan_types.filter((item) => typeof item === "string" && item.trim())
    : [];

  const progressBarTone =
    status === "completed"
      ? "bg-green-400"
      : status === "partial"
        ? "bg-amber-400"
        : status === "failed"
          ? "bg-red-400"
          : status === "cancelled"
            ? "bg-gray-600"
            : "bg-brass-400";

  const terminalCopy =
    status === "failed"
      ? {
          label: "Failure",
          tone: "border-red-500/25 bg-red-500/[0.05] text-red-200",
          message: errorMessage || stateMessage || "Scan failed before completion.",
        }
      : status === "partial"
        ? {
            label: "Partial scan",
            tone: "border-amber-500/25 bg-amber-500/[0.05] text-amber-200",
            message:
              errorMessage ||
              stateMessage ||
              "Some scanners did not complete, so results may be incomplete.",
          }
        : status === "cancelled"
          ? {
              label: "Cancelled",
              tone: "border-gray-800 bg-[#0b0c0d] text-gray-400",
              message: errorMessage || stateMessage || "Scan cancelled before completion.",
            }
          : null;

  return (
    <div
      className={embedded ? "p-5" : "mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"}
    >
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="eyebrow">Scan pipeline</p>
          <h3 className="mt-1 truncate font-display text-xl text-white">{name}</h3>
        </div>
        <div className="flex items-center gap-4">
          <span
            className={`rounded-full border px-3 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${statusMeta.tone}`}
          >
            {statusMeta.label}
          </span>
          <span className="font-display text-2xl leading-none text-brass-300">{progress}%</span>
        </div>
      </div>

      <div
        className="mb-5 h-1 overflow-hidden rounded-full bg-gray-800"
        role="progressbar"
        aria-valuenow={progress}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`${name} scan progress`}
      >
        <div
          className={`h-full rounded-full transition-[width] duration-500 ${progressBarTone}`}
          style={{ width: `${progress}%` }}
        />
      </div>

      <div role="list" aria-label="Scan stages" className="flex items-start overflow-x-auto pb-1">
        {PIPELINE_STAGES.map((stage, index) => (
          <Fragment key={stage.key}>
            {index > 0 && (
              <div
                aria-hidden="true"
                className={`mt-[21px] h-0.5 min-w-4 flex-1 rounded-full ${connectorTone(
                  stageStates[index - 1]
                )}`}
              />
            )}
            <StageNode stage={stage} state={stageStates[index]} />
          </Fragment>
        ))}
      </div>

      {isTerminal && terminalCopy && (
        <div
          className={`mt-5 flex flex-wrap items-start gap-x-2 gap-y-1 rounded-onyx border px-3.5 py-2.5 font-mono text-[11px] leading-5 ${terminalCopy.tone}`}
        >
          <span className="shrink-0 text-[10px] uppercase tracking-eyebrow opacity-80">
            {terminalCopy.label}
          </span>
          <span className="min-w-0 break-words">{terminalCopy.message}</span>
        </div>
      )}

      {!isTerminal && (activeScanner || stateMessage) && (
        <div className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-gray-800/80 pt-4">
          <span className="flex items-center gap-2">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-brass-400" />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Current
            </span>
            <span className="font-mono text-[11px] text-gray-200">
              {activeScanner || stateMessage}
            </span>
          </span>
          {stateMessage && activeScanner && !sameMessage(stateMessage, activeScanner) && (
            <span className="font-mono text-[10px] text-gray-500">{stateMessage}</span>
          )}
        </div>
      )}

      {scanners.length > 0 && (
        <div className="mt-5 border-t border-gray-800/80 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
              Scanners
            </p>
            <p className="font-mono text-[10px] text-gray-500">
              <span className="text-green-300">{counts.completed} complete</span>
              {counts.running > 0 && (
                <span className="text-brass-300"> · {counts.running} running</span>
              )}
              {counts.failed > 0 && <span className="text-red-300"> · {counts.failed} failed</span>}
              {counts.skipped > 0 && <span> · {counts.skipped} skipped</span>}
              {counts.pending > 0 && <span> · {counts.pending} queued</span>}
            </p>
          </div>

          <ul className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {scanners.map((scanner) => {
              const style = SCANNER_STYLES[scanner.state];
              const detail =
                scanner.state === "failed"
                  ? cleanText(scanner.error) || cleanText(scanner.message)
                  : scanner.state === "skipped"
                    ? cleanText(scanner.message)
                    : cleanText(scanner.message) && !sameMessage(scanner.message, style.label)
                      ? cleanText(scanner.message)
                      : "";
              const findingsCount = Number(scanner.findings);
              const label =
                scanner.state === "completed" && Number.isFinite(findingsCount)
                  ? `${style.label} · ${findingsCount}`
                  : style.label;

              return (
                <li
                  key={scanner.name}
                  className={`flex min-w-0 items-start gap-2 rounded-onyx border px-3 py-2 ${style.frame}`}
                >
                  <span className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${style.dot}`} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-mono text-[11px] text-gray-200">
                        {scanner.name}
                      </span>
                      <span
                        className={`shrink-0 font-mono text-[9px] uppercase tracking-wider ${style.text}`}
                      >
                        {label}
                      </span>
                    </div>
                    {detail && (
                      <p className="mt-0.5 break-words font-mono text-[10px] leading-4 text-gray-500">
                        {detail}
                      </p>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {scanners.length === 0 && requestedTypes.length > 0 && (
        <div className="mt-5 border-t border-gray-800/80 pt-4">
          <p className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Requested scanners
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {requestedTypes.slice(0, 24).map((type) => (
              <span
                key={type}
                className="rounded-full border border-gray-800 bg-[#0b0c0d] px-2.5 py-1 font-mono text-[10px] text-gray-400"
              >
                {type}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export default ScanPipeline;
