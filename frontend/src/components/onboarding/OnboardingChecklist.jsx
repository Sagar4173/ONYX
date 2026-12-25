import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  BoltIcon,
  CheckCircleIcon,
  CheckIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  FolderPlusIcon,
  MagnifyingGlassIcon,
  PlayIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";

const STEP_ICONS = {
  verify_email: EnvelopeIcon,
  create_project: FolderPlusIcon,
  run_first_scan: PlayIcon,
  review_findings: MagnifyingGlassIcon,
  automation: BoltIcon,
};

const stepStatus = (step) => step.status || (step.complete ? "complete" : "todo");

const iconShellClass = (status) => {
  if (status === "complete") {
    return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  }
  if (status === "in_progress") {
    return "border-brass-500/40 bg-brass-500/10 text-brass-300";
  }
  if (status === "attention") {
    return "border-amber-500/40 bg-amber-500/10 text-amber-300";
  }
  return "border-gray-800 bg-[#0b0c0d] text-gray-500";
};

const PrimaryAction = ({ href, children }) => (
  <Link
    to={href}
    className="inline-flex items-center justify-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
  >
    {children}
    <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" />
  </Link>
);

const SecondaryAction = ({ href, children }) => (
  <Link
    to={href}
    className="inline-flex items-center gap-1.5 text-[11px] font-medium text-gray-500 transition-colors hover:text-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400 rounded-sm"
  >
    {children}
    <ArrowRightIcon className="h-3 w-3" aria-hidden="true" />
  </Link>
);

export const OnboardingOptionalSteps = ({ steps = [], className = "" }) => {
  if (!steps.length) return null;

  return (
    <div className={className}>
      <p className="eyebrow mb-3">Optional next step</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {steps.map((step) => {
          const status = stepStatus(step);
          const Icon = STEP_ICONS[step.key] || BoltIcon;
          return (
            <div
              key={step.key}
              className="rounded-panel border border-gray-800/80 bg-[#0b0c0d] p-4"
            >
              <div className="flex items-start gap-3">
                <span
                  className={`mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-onyx border ${iconShellClass(status)}`}
                >
                  {step.complete ? (
                    <CheckIcon className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-medium text-gray-200">{step.label}</h3>
                    {step.complete && (
                      <span className="rounded border border-emerald-500/25 bg-emerald-500/[0.06] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-emerald-300">
                        On
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-gray-500">{step.description}</p>
                  {step.action_url && step.action_label && (
                    <div className="mt-3">
                      <SecondaryAction href={step.action_url}>{step.action_label}</SecondaryAction>
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

const OnboardingChecklist = ({
  status,
  variant = "dashboard",
  onDismiss,
  isDismissing = false,
}) => {
  if (!status?.steps?.length) return null;

  const steps = status.steps;
  const completedCount =
    status.completion?.completed ?? steps.filter((step) => step.complete).length;
  const totalCount = status.completion?.total ?? steps.length;
  const percent =
    status.completion?.percent ??
    (totalCount ? Math.round((completedCount / totalCount) * 100) : 0);
  const isPage = variant === "page";
  const headingId = "onboarding-checklist-heading";

  return (
    <section className="onyx-card mb-6 overflow-hidden" aria-labelledby={headingId}>
      <div className="border-b border-gray-800/80 p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="eyebrow mb-2 text-brass-400/80">Getting started</p>
            <h2
              id={headingId}
              className="font-display text-2xl leading-tight tracking-tight text-white sm:text-3xl"
            >
              {status.should_show_welcome
                ? "Go from zero to your first findings"
                : "Finish setting up your workspace"}
            </h2>
            <p className="mt-2 max-w-2xl text-xs leading-relaxed text-gray-500">
              {status.should_show_welcome
                ? "Your account is ready. Connect a repository, run a baseline scan, and review what it finds. Progress saves automatically."
                : "Your progress is saved. Pick up at the highlighted step whenever you are ready."}
            </p>
          </div>
          <div className="flex flex-shrink-0 flex-wrap items-center gap-2">
            {!isPage && (
              <Link
                to="/onboarding"
                className="rounded-onyx border border-gray-800 px-3 py-1.5 text-[11px] font-medium text-gray-400 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                Full guide
              </Link>
            )}
            {onDismiss && (
              <button
                type="button"
                onClick={onDismiss}
                disabled={isDismissing}
                className="inline-flex items-center gap-1.5 rounded-onyx border border-gray-800 px-3 py-1.5 text-[11px] font-medium text-gray-500 transition-colors hover:border-gray-700 hover:text-gray-200 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
              >
                <XMarkIcon className="h-3.5 w-3.5" aria-hidden="true" />
                {isDismissing ? "Hiding..." : "Hide guide"}
              </button>
            )}
          </div>
        </div>

        <div className="mt-5 flex items-center gap-3">
          <div
            className="h-1.5 flex-1 overflow-hidden rounded-full bg-gray-800"
            role="progressbar"
            aria-label="Setup progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent}
            aria-valuetext={`${completedCount} of ${totalCount} steps complete`}
          >
            <div
              className="h-full rounded-full bg-brass-400 transition-[width] duration-500"
              style={{ width: `${percent}%` }}
            />
          </div>
          <span className="flex-shrink-0 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
            {completedCount} / {totalCount} complete
          </span>
        </div>
      </div>

      <ol className="divide-y divide-gray-800/70">
        {steps.map((step, index) => {
          const statusValue = stepStatus(step);
          const isActive = step.key === status.next_step && !step.complete;
          const Icon = STEP_ICONS[step.key] || CheckCircleIcon;
          const hasPrimaryAction =
            isActive && step.action_url && step.action_label && !step.complete;
          const hasPageAction = isPage && step.complete && step.action_url && step.action_label;
          const titleTone = step.complete ? "text-gray-400" : "text-gray-100";

          return (
            <li
              key={step.key}
              aria-current={isActive ? "step" : undefined}
              className={`flex items-start gap-4 px-5 py-4 transition-colors sm:px-6 ${
                isActive ? "bg-brass-500/[0.035]" : ""
              }`}
            >
              <span
                className={`mt-0.5 flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full border ${iconShellClass(statusValue)}`}
                aria-hidden="true"
              >
                {step.complete ? (
                  <CheckIcon className="h-4 w-4" />
                ) : isActive ? (
                  <span className="font-mono text-xs font-semibold">{index + 1}</span>
                ) : statusValue === "attention" ? (
                  <ExclamationTriangleIcon className="h-4 w-4" />
                ) : (
                  <Icon className="h-4 w-4" />
                )}
              </span>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className={`text-sm font-medium ${titleTone}`}>{step.label}</h3>
                  {step.complete && <span className="sr-only">Completed</span>}
                  {isActive && stepStatus(step) !== "in_progress" && (
                    <span className="rounded border border-brass-500/30 bg-brass-500/10 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-300">
                      Next step
                    </span>
                  )}
                  {stepStatus(step) === "in_progress" && (
                    <span className="rounded border border-brass-500/25 bg-brass-500/[0.06] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-brass-300">
                      Running
                    </span>
                  )}
                  {stepStatus(step) === "attention" && (
                    <span className="rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-eyebrow text-amber-300">
                      Needs attention
                    </span>
                  )}
                </div>
                <p className="mt-1 max-w-2xl text-xs leading-relaxed text-gray-500">
                  {step.description}
                </p>
                {hasPrimaryAction && (
                  <div className="mt-3">
                    <PrimaryAction href={step.action_url}>{step.action_label}</PrimaryAction>
                  </div>
                )}
                {hasPageAction && (
                  <div className="mt-2">
                    <SecondaryAction href={step.action_url}>{step.action_label}</SecondaryAction>
                  </div>
                )}
              </div>
            </li>
          );
        })}
      </ol>

      {isPage && status.optional_steps?.length > 0 && (
        <div className="border-t border-gray-800/80 bg-white/[0.012] p-5 sm:p-6">
          <OnboardingOptionalSteps steps={status.optional_steps} />
        </div>
      )}
    </section>
  );
};

export default OnboardingChecklist;
