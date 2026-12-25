import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  ExclamationTriangleIcon,
  PlayIcon,
  RocketLaunchIcon,
} from "@heroicons/react/24/outline";

/**
 * Contextual next-step callout on the user's first project page. It mirrors
 * the guide's derived state, so it disappears as soon as the first scan is
 * reviewed or the guide is hidden/completed.
 */
const ProjectOnboardingCallout = ({ status, projectId, onStartScan, isStarting = false }) => {
  if (!status?.eligible || !status.show_checklist || !projectId) return null;
  if (status.next_step !== "run_first_scan" && status.next_step !== "review_findings") {
    return null;
  }

  const targetProjectId = status.latest_report?.project_id || status.primary_project?.id;
  if (targetProjectId && targetProjectId !== projectId) return null;

  const step = status.steps?.find((item) => item.key === status.next_step);
  const stepIndex = status.steps?.findIndex((item) => item.key === status.next_step) ?? -1;
  const totalSteps = status.steps?.length || 4;
  const stepNumber = stepIndex >= 0 ? stepIndex + 1 : 3;

  if (status.next_step === "run_first_scan") {
    const scanStatus = step?.status || "todo";
    if (scanStatus === "in_progress") {
      return (
        <section
          className="mb-6 flex items-start gap-3 rounded-panel border border-brass-500/25 bg-brass-500/[0.05] p-4 sm:p-5"
          aria-label="Onboarding next step"
        >
          <span className="mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-onyx border border-brass-500/30 bg-brass-500/10 text-brass-300">
            <RocketLaunchIcon className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="eyebrow text-brass-300">
              Getting started · Step {stepNumber} of {totalSteps}
            </p>
            <h2 className="mt-1 font-display text-xl text-white">Your first scan is running</h2>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed text-gray-400">
              Live progress streams below. You can keep this page open or return later — the scan
              continues on the server.
            </p>
          </div>
        </section>
      );
    }

    const needsAttention = scanStatus === "attention";
    return (
      <section
        className={`mb-6 flex flex-col gap-4 rounded-panel border p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5 ${
          needsAttention
            ? "border-amber-500/30 bg-amber-500/[0.05]"
            : "border-brass-500/25 bg-brass-500/[0.05]"
        }`}
        aria-label="Onboarding next step"
      >
        <div className="flex items-start gap-3">
          <span
            className={`mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-onyx border ${
              needsAttention
                ? "border-amber-500/35 bg-amber-500/10 text-amber-300"
                : "border-brass-500/30 bg-brass-500/10 text-brass-300"
            }`}
          >
            {needsAttention ? (
              <ExclamationTriangleIcon className="h-4 w-4" aria-hidden="true" />
            ) : (
              <PlayIcon className="h-4 w-4" aria-hidden="true" />
            )}
          </span>
          <div className="min-w-0">
            <p className={`eyebrow ${needsAttention ? "text-amber-300" : "text-brass-300"}`}>
              Getting started · Step {stepNumber} of {totalSteps}
            </p>
            <h2 className="mt-1 font-display text-xl text-white">
              {needsAttention ? "Your first scan did not finish" : "Run your first scan"}
            </h2>
            <p className="mt-1 max-w-3xl text-xs leading-relaxed text-gray-400">
              {needsAttention
                ? "Inspect the previous run in Scan History, or start another scan with the scanners configured for this project."
                : "This project is connected. Start a baseline scan and watch every scanner report live below."}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onStartScan}
          disabled={isStarting}
          className="inline-flex flex-shrink-0 items-center justify-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
        >
          <PlayIcon className="h-3.5 w-3.5" aria-hidden="true" />
          {isStarting ? "Starting..." : needsAttention ? "Start another scan" : "Start first scan"}
        </button>
      </section>
    );
  }

  if (!step?.action_url) return null;
  return (
    <section
      className="mb-6 flex flex-col gap-4 rounded-panel border border-emerald-500/25 bg-emerald-500/[0.045] p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5"
      aria-label="Onboarding next step"
    >
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-onyx border border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
          <RocketLaunchIcon className="h-4 w-4" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <p className="eyebrow text-emerald-300">
            Getting started · Step {stepNumber} of {totalSteps}
          </p>
          <h2 className="mt-1 font-display text-xl text-white">Your first scan is ready</h2>
          <p className="mt-1 max-w-3xl text-xs leading-relaxed text-gray-400">
            Open the report to review findings, triage what matters, and finish setup.
          </p>
        </div>
      </div>
      <Link
        to={step.action_url}
        className="inline-flex flex-shrink-0 items-center justify-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
      >
        {step.action_label || "Review findings"}
        <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" />
      </Link>
    </section>
  );
};

export default ProjectOnboardingCallout;
