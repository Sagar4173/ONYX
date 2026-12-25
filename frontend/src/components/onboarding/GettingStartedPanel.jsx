import toast from "react-hot-toast";
import { ClockIcon } from "@heroicons/react/24/outline";
import { getApiErrorMessage } from "../../services/api";
import { useOnboarding } from "../../hooks/useOnboarding";
import OnboardingChecklist from "./OnboardingChecklist";

/**
 * Dashboard onboarding surface: active checklist or a quiet resume bar after
 * the user hides it. Legacy workspaces with data are never interrupted.
 */
const GettingStartedPanel = () => {
  const { status, dismiss, restart } = useOnboarding();

  if (!status || !status.eligible) return null;

  if (status.show_checklist) {
    const handleDismiss = () => {
      dismiss.mutate(undefined, {
        onSuccess: () => toast("Setup guide hidden. Resume it anytime from this dashboard."),
        onError: (error) =>
          toast.error(getApiErrorMessage(error, "Could not hide the setup guide.")),
      });
    };
    return (
      <OnboardingChecklist
        status={status}
        variant="dashboard"
        onDismiss={handleDismiss}
        isDismissing={dismiss.isPending}
      />
    );
  }

  if (status.dismissed && !status.completed) {
    const handleResume = () => {
      restart.mutate(undefined, {
        onSuccess: () => toast.success("Setup guide resumed."),
        onError: (error) =>
          toast.error(getApiErrorMessage(error, "Could not resume the setup guide.")),
      });
    };
    return (
      <section
        className="mb-6 flex flex-col gap-4 rounded-panel border border-gray-800/80 bg-[#0e1011] p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5"
        aria-label="Setup guide paused"
      >
        <div className="flex items-start gap-3">
          <span className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-onyx border border-gray-800 text-gray-500">
            <ClockIcon className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <p className="eyebrow">Setup guide paused</p>
            <p className="mt-1 text-sm text-gray-300">
              Continue from your saved step whenever you are ready.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleResume}
          disabled={restart.isPending}
          className="inline-flex flex-shrink-0 items-center justify-center rounded-onyx border border-brass-500/30 bg-brass-500/[0.06] px-4 py-2 text-xs font-semibold text-brass-200 transition-colors hover:border-brass-500/50 hover:text-white disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400"
        >
          {restart.isPending ? "Resuming..." : "Resume setup"}
        </button>
      </section>
    );
  }

  return null;
};

export default GettingStartedPanel;
