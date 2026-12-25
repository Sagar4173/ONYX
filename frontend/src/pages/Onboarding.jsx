import { Link } from "react-router-dom";
import toast from "react-hot-toast";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  ClockIcon,
  RocketLaunchIcon,
} from "@heroicons/react/24/outline";
import { PageContainer, PageHeader, ErrorState, LoadingState } from "../layouts";
import { OnboardingChecklist, OnboardingOptionalSteps } from "../components/onboarding";
import { useOnboarding } from "../hooks/useOnboarding";
import { getApiErrorMessage } from "../services/api";

const CompletionCard = ({ status }) => {
  const latestReport = status.latest_completed_report || status.latest_report;
  const hasReport = latestReport?.id && latestReport?.status !== "failed";

  return (
    <section className="onyx-card overflow-hidden" aria-labelledby="onboarding-complete-heading">
      <div className="border-b border-gray-800/80 p-5 sm:p-6">
        <div className="flex items-start gap-4">
          <span className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-onyx border border-emerald-500/30 bg-emerald-500/10 text-emerald-300">
            <CheckCircleIcon className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="eyebrow text-emerald-300">Setup complete</p>
            <h2
              id="onboarding-complete-heading"
              className="mt-1 font-display text-3xl leading-tight tracking-tight text-white"
            >
              Your workspace is set up
            </h2>
            <p className="mt-2 max-w-2xl text-xs leading-relaxed text-gray-500">
              Your first repository is connected, a baseline scan has run, and the report has been
              reviewed. Your posture now updates on the dashboard as new scans finish.
            </p>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-panel border border-gray-800/80 bg-[#0b0c0d] p-4">
            <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
              Projects
            </p>
            <p className="mt-1 font-display text-2xl text-white">{status.counts?.projects ?? 0}</p>
          </div>
          <div className="rounded-panel border border-gray-800/80 bg-[#0b0c0d] p-4">
            <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">Scans</p>
            <p className="mt-1 font-display text-2xl text-white">{status.counts?.scans ?? 0}</p>
          </div>
          <div className="col-span-2 rounded-panel border border-gray-800/80 bg-[#0b0c0d] p-4 sm:col-span-1">
            <p className="font-mono text-[9px] uppercase tracking-eyebrow text-gray-600">
              Latest report
            </p>
            <p className="mt-1 truncate text-sm text-gray-200">
              {latestReport?.project_name || "No report yet"}
            </p>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-3">
          {hasReport && (
            <Link
              to={`/report/${latestReport.id}`}
              className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
            >
              Open latest report
              <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          )}
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 px-4 py-2 text-xs font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          >
            Back to dashboard
          </Link>
        </div>
      </div>

      {status.optional_steps?.length > 0 && (
        <div className="bg-white/[0.012] p-5 sm:p-6">
          <OnboardingOptionalSteps steps={status.optional_steps} />
        </div>
      )}
    </section>
  );
};

const PausedCard = ({ onResume, isResuming }) => (
  <section className="onyx-card p-5 sm:p-6" aria-labelledby="onboarding-paused-heading">
    <div className="flex items-start gap-4">
      <span className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-onyx border border-gray-800 text-gray-500">
        <ClockIcon className="h-5 w-5" aria-hidden="true" />
      </span>
      <div className="min-w-0">
        <p className="eyebrow">Setup guide paused</p>
        <h2
          id="onboarding-paused-heading"
          className="mt-1 font-display text-3xl leading-tight tracking-tight text-white"
        >
          Pick up where you left off
        </h2>
        <p className="mt-2 max-w-2xl text-xs leading-relaxed text-gray-500">
          The guide is hidden from your dashboard, but your progress is saved. Resume whenever you
          are ready.
        </p>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={onResume}
            disabled={isResuming}
            className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
          >
            {isResuming ? "Resuming..." : "Resume setup"}
          </button>
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 px-4 py-2 text-xs font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          >
            Back to dashboard
          </Link>
        </div>
      </div>
    </div>
  </section>
);

const LegacyCard = () => (
  <section className="onyx-card p-5 sm:p-6" aria-labelledby="onboarding-legacy-heading">
    <div className="flex items-start gap-4">
      <span className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-onyx border border-brass-500/25 bg-brass-500/10 text-brass-300">
        <RocketLaunchIcon className="h-5 w-5" aria-hidden="true" />
      </span>
      <div className="min-w-0">
        <p className="eyebrow">Your workspace</p>
        <h2
          id="onboarding-legacy-heading"
          className="mt-1 font-display text-3xl leading-tight tracking-tight text-white"
        >
          You already have history here
        </h2>
        <p className="mt-2 max-w-2xl text-xs leading-relaxed text-gray-500">
          The getting-started guide is meant for new workspaces. Since this account already has
          projects or scans, it stays out of your way. Create another project whenever you are
          ready.
        </p>
        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 rounded-onyx bg-brass-400 px-4 py-2 text-xs font-semibold text-gray-950 transition-colors hover:bg-brass-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0e1011]"
          >
            Open dashboard
          </Link>
          <Link
            to="/projects"
            className="inline-flex items-center gap-2 rounded-onyx border border-gray-800 px-4 py-2 text-xs font-medium text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
          >
            View projects
          </Link>
        </div>
      </div>
    </div>
  </section>
);

const Onboarding = () => {
  const { status, isLoading, error, refetch, dismiss, restart } = useOnboarding();

  const handleDismiss = () => {
    dismiss.mutate(undefined, {
      onSuccess: () => toast("Setup guide hidden. Resume it anytime from this page."),
      onError: (mutationError) =>
        toast.error(getApiErrorMessage(mutationError, "Could not hide the setup guide.")),
    });
  };

  const handleRestart = () => {
    restart.mutate(undefined, {
      onSuccess: () => toast.success("Setup guide resumed."),
      onError: (mutationError) =>
        toast.error(getApiErrorMessage(mutationError, "Could not resume the setup guide.")),
    });
  };

  return (
    <PageContainer>
      <PageHeader
        title="Getting started"
        description="Connect a repository, run a baseline scan, and review your first report. Progress is derived from real workspace activity."
        icon={RocketLaunchIcon}
        breadcrumb={["Getting started"]}
      />

      {isLoading ? (
        <LoadingState message="Loading setup guide..." cards={1} />
      ) : error ? (
        <ErrorState
          title="Could not load the setup guide"
          message="Check your connection and try again."
          onRetry={refetch}
        />
      ) : !status ? null : status.show_checklist ? (
        <OnboardingChecklist
          status={status}
          variant="page"
          onDismiss={handleDismiss}
          isDismissing={dismiss.isPending}
        />
      ) : !status.eligible ? (
        <LegacyCard />
      ) : status.completed ? (
        <CompletionCard status={status} />
      ) : status.dismissed ? (
        <PausedCard onResume={handleRestart} isResuming={restart.isPending} />
      ) : null}
    </PageContainer>
  );
};

export default Onboarding;
