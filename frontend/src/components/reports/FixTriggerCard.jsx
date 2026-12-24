import { Link } from "react-router-dom";
import { SparklesIcon } from "@heroicons/react/24/outline";
import { Badge, Button } from "../ui/StyleComponents";
import { useAIFeatures } from "../../hooks/useAIFeatures";

const STATUS_BADGES = {
  dry_run: { variant: "info", label: "Dry run" },
  awaiting_approval: { variant: "info", label: "Awaiting approval" },
  pr_created: { variant: "success", label: "PR opened" },
  verified: { variant: "success", label: "Verified" },
};

const EXPLAIN_COPY =
  "Approval flow disabled (AUTO_FIX_REQUIRES_APPROVAL=false) — auto-fix is unavailable without review.";

export function FixTriggerCard({ fix, scanId, findingId, projectId }) {
  const { data: features } = useAIFeatures();
  const approvalRequired = features?.auto_fix_requires_approval !== false;
  const badge = fix.run ? STATUS_BADGES[fix.run.status] : null;
  const readOnlyBlocked = !fix.run && fix.error?.kind === "read_only";
  const settingsPath = projectId ? `/project/${projectId}?tab=settings` : "/projects";

  return (
    <div className="rounded-onyx border border-gray-800/80 bg-[#0e1011] p-4">
      <div className="mb-1 flex items-center justify-between gap-2">
        <h2 className="font-mono text-xs uppercase tracking-wider text-white">Fix-PR</h2>
        {badge && <Badge variant={badge.variant}>{badge.label}</Badge>}
        {!badge && readOnlyBlocked && <Badge variant="warning">Read-only credentials</Badge>}
        {!badge && !readOnlyBlocked && fix.error && (
          <Badge variant="danger">Last attempt failed</Badge>
        )}
      </div>
      <p className="mb-3 text-xs leading-relaxed text-gray-500">
        Generate a patch with the fix agent, review the diff, then approve the pull request.
      </p>
      {readOnlyBlocked && (
        <p className="mb-3 rounded-onyx border border-amber-500/25 bg-amber-500/[0.06] p-2.5 text-xs leading-relaxed text-amber-200/90">
          Your GitHub connection is read-only. Add a project access token in{" "}
          <Link
            to={settingsPath}
            className="text-brass-300 underline decoration-dotted underline-offset-2 hover:text-brass-200"
          >
            Project Settings → Repository
          </Link>{" "}
          to enable Fix-PR.
        </p>
      )}
      <Button
        size="sm"
        className="w-full"
        isLoading={fix.isProposing}
        disabled={!approvalRequired || fix.isApproving}
        title={
          !approvalRequired ? EXPLAIN_COPY : fix.isApproving ? "Approval in progress…" : undefined
        }
        leftIcon={<SparklesIcon className="h-4 w-4" />}
        onClick={() => fix.propose({ scanId, findingId })}
      >
        {fix.run ? "Propose again" : "Propose fix"}
      </Button>
      {!approvalRequired && <p className="mt-2 text-xs text-gray-500">{EXPLAIN_COPY}</p>}
    </div>
  );
}
