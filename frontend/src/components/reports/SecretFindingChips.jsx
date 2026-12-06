import { ExclamationTriangleIcon, InformationCircleIcon } from "@heroicons/react/24/outline";

export function SecretFindingChips({ finding }) {
  const isSecretFinding =
    finding.scanner?.toLowerCase() === "gitleaks" ||
    finding.title?.toLowerCase().includes("secret") ||
    finding.title?.toLowerCase().includes("credential");

  if (!isSecretFinding) return null;

  const isPlaceholder = finding.metadata?.is_placeholder;
  const isExampleFile = finding.metadata?.is_example_file;
  const isLikelyReal = finding.metadata?.is_likely_real !== false;

  if (!isLikelyReal) {
    return (
      <span className="inline-flex items-center rounded border border-blue-500/25 bg-blue-500/[0.06] px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-blue-300">
        <InformationCircleIcon className="mr-1 h-3 w-3" />
        {isPlaceholder ? "Placeholder Credential" : "Example File"}
      </span>
    );
  }

  if (isExampleFile) {
    return (
      <span className="inline-flex items-center rounded border border-orange-500/25 bg-orange-500/[0.06] px-2 py-0.5 font-mono text-[9px] uppercase tracking-wider text-orange-300">
        <ExclamationTriangleIcon className="mr-1 h-3 w-3" />
        Verify - May Be Real
      </span>
    );
  }

  return null;
}
