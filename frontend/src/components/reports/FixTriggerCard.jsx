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

export function FixTriggerCard({ fix, scanId, findingId }) {
  const { data: features } = useAIFeatures();
  const approvalRequired = features?.auto_fix_requires_approval !== false;
  const badge = fix.run ? STATUS_BADGES[fix.run.status] : null;

  return (
    <div className="rounded-onyx border border-gray-800/80 bg-[#0e1011] p-4">
      <div className="mb-1 flex items-center justify-between gap-2">
        <h2 className="font-mono text-xs uppercase tracking-wider text-white">Fix-PR</h2>
        {badge && <Badge variant={badge.variant}>{badge.label}</Badge>}
        {!badge && fix.error && <Badge variant="danger">Last attempt failed</Badge>}
      </div>
      <p className="mb-3 text-xs leading-relaxed text-gray-500">
        Generate a patch with the fix agent, review the diff, then approve the pull request.
      </p>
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
