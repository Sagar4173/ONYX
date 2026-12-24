import {
  ShieldCheckIcon,
  CodeBracketIcon,
  KeyIcon,
  CubeIcon,
  CloudIcon,
  BeakerIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";

const REPOSITORY_STAGES = [
  { key: "sast", label: "SAST", icon: ShieldCheckIcon },
  { key: "secrets", label: "Secrets", icon: KeyIcon },
  { key: "dependency", label: "Dependencies", icon: CubeIcon },
  { key: "container", label: "Container", icon: BeakerIcon },
  { key: "iac", label: "IaC", icon: CloudIcon },
  { key: "dast", label: "DAST", icon: SparklesIcon },
];

const STATUS_TONES = {
  completed: "border-green-500/30 bg-green-500/10 text-green-300",
  partial: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  failed: "border-red-500/30 bg-red-500/10 text-red-300",
  cancelled: "border-gray-700 bg-gray-800/40 text-gray-400",
};

const NodeState = ({ stage, progress }) => {
  const isActive = progress >= stage.min && progress < stage.max;
  const isComplete = progress >= stage.max;
  const Icon = stage.icon;

  const frame = isComplete
    ? "border-green-500/50 bg-green-500/10 text-green-300"
    : isActive
      ? "border-brass-400/70 bg-brass-400/10 text-brass-300"
      : "border-gray-800 bg-[#0b0c0d] text-gray-600";

  return (
    <div className="flex flex-col items-center">
      <div
        className={`relative flex h-11 w-11 items-center justify-center rounded-onyx border transition-colors ${frame}`}
      >
        {isComplete ? (
          <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2.2}
              d="M5 13l4 4L19 7"
            />
          </svg>
        ) : (
          <Icon className="h-5 w-5" />
        )}
        {isActive && (
          <span className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-brass-400" />
        )}
      </div>
      <span
        className={`mt-2.5 font-mono text-[9px] uppercase tracking-wider ${
          isComplete ? "text-green-400" : isActive ? "text-brass-300" : "text-gray-600"
        }`}
      >
        {stage.label}
      </span>
    </div>
  );
};

const ScanPipeline = ({
  liveScanData,
  scanProgress,
  activeScan,
  projectName,
  embedded = false,
}) => {
  const scan = activeScan ?? liveScanData?.activeScan;
  const progress = scanProgress ?? liveScanData?.scanProgress ?? 0;
  const name = projectName ?? scan?.project_name ?? "Repository";

  if (!scan) return null;

  const requestedTypes = Array.isArray(scan.scan_types) ? scan.scan_types : [];
  const selectedStages = REPOSITORY_STAGES.filter((stage) =>
    requestedTypes.length > 0 ? requestedTypes.includes(stage.key) : true
  );
  const activeStages = selectedStages.length > 0 ? selectedStages : REPOSITORY_STAGES;
  const stageSpan = 58 / activeStages.length;
  const stages = [
    { key: "initialize", label: "Initialize", min: 0, max: 10, icon: SparklesIcon },
    { key: "clone", label: "Clone", min: 10, max: 20, icon: CodeBracketIcon },
    ...activeStages.map((stage, index) => ({
      ...stage,
      min: 20 + index * stageSpan,
      max: 20 + (index + 1) * stageSpan,
    })),
    { key: "process", label: "Process", min: 78, max: 92, icon: BeakerIcon },
    { key: "finalize", label: "Finalize", min: 92, max: 100, icon: CloudIcon },
  ];

  const status = scan.status || "running";
  const tone = STATUS_TONES[status] || "border-brass-500/30 bg-brass-500/[0.08] text-brass-300";

  return (
    <div
      className={embedded ? "p-5" : "mb-6 rounded-panel border border-gray-800/80 bg-[#0e1011] p-6"}
    >
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="eyebrow">Scan pipeline</p>
          <h3 className="mt-1 font-display text-xl text-white">{name}</h3>
        </div>
        <div className="flex items-center gap-4">
          <span
            className={`rounded-full border px-3 py-1 font-mono text-[10px] uppercase tracking-eyebrow ${tone}`}
          >
            {status}
          </span>
          <span className="font-display text-2xl leading-none text-brass-300">
            {Math.round(progress)}%
          </span>
        </div>
      </div>

      <div className="relative">
        <svg
          className="pointer-events-none absolute left-0 top-[22px] h-2 w-full"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <line
            x1="24"
            y1="3"
            x2="100%"
            y2="3"
            stroke="#3b3a36"
            strokeWidth="1.5"
            strokeDasharray="3 4"
          />
          <line
            x1="24"
            y1="3"
            x2={`${24 + (Math.min(progress, 100) / 100) * 90}%`}
            y2="3"
            stroke="#d3a747"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>

        <div className="relative flex justify-between gap-2 overflow-x-auto pb-1">
          {stages.map((stage) => (
            <NodeState key={stage.key} stage={stage} progress={progress} />
          ))}
        </div>
      </div>

      {scan.current_scanner && (
        <div className="mt-5 flex items-center gap-2 border-t border-gray-800/80 pt-4">
          <span className="h-1.5 w-1.5 rounded-full bg-brass-400" />
          <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-600">
            Current
          </span>
          <span className="font-mono text-[11px] text-gray-300">{scan.current_scanner}</span>
        </div>
      )}
    </div>
  );
};

export default ScanPipeline;
