export const RESPONSE_STATUSES = [
  "needs_review",
  "confirmed",
  "rotated",
  "false_positive",
  "accepted_risk",
];

export const RESPONSE_STATUS_META = {
  needs_review: {
    label: "Needs review",
    shortLabel: "Review",
    description: "No human decision has been recorded yet.",
    className: "border-brass-500/30 bg-brass-500/[0.08] text-brass-200",
    tone: "text-brass-300",
  },
  confirmed: {
    label: "Confirmed real",
    shortLabel: "Confirmed",
    description: "A human confirmed the credential is real; rotation is pending.",
    className: "border-orange-500/30 bg-orange-500/[0.08] text-orange-200",
    tone: "text-orange-300",
  },
  rotated: {
    label: "Rotated / revoked",
    shortLabel: "Rotated",
    description: "The exposed credential was invalidated with the provider.",
    className: "border-green-500/30 bg-green-500/[0.08] text-green-300",
    tone: "text-green-400",
  },
  false_positive: {
    label: "False positive",
    shortLabel: "False positive",
    description: "The finding is not a real credential.",
    className: "border-gray-700 bg-gray-800/40 text-gray-300",
    tone: "text-gray-400",
  },
  accepted_risk: {
    label: "Accepted risk",
    shortLabel: "Accepted",
    description: "The credential is real and the project formally accepts the risk.",
    className: "border-purple-500/30 bg-purple-500/[0.08] text-purple-200",
    tone: "text-purple-300",
  },
};

const NEXT_STATUSES = {
  needs_review: ["confirmed", "false_positive", "accepted_risk"],
  confirmed: ["rotated", "false_positive", "accepted_risk", "needs_review"],
  rotated: ["needs_review"],
  false_positive: ["needs_review"],
  accepted_risk: ["needs_review"],
};

export function responseStatusMeta(status) {
  return RESPONSE_STATUS_META[status] || RESPONSE_STATUS_META.needs_review;
}

export function nextResponseStatuses(status) {
  return NEXT_STATUSES[status] || NEXT_STATUSES.needs_review;
}

export function requiresNote(status) {
  return ["rotated", "false_positive", "accepted_risk"].includes(status);
}

export function formatDetectionStatus(status) {
  const labels = {
    active: "Active",
    resolved: "Resolved",
    dismissed: "Dismissed",
  };
  return labels[status] || status || "Unknown";
}

export function formatEventTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString();
}

export function eventLabel(action) {
  const labels = {
    confirmed: "Confirmed real",
    rotated: "Rotated or revoked",
    false_positive: "Marked false positive",
    accepted_risk: "Accepted risk",
    reopened: "Reopened for review",
    evidence_added: "Evidence added",
    detected_again: "Detected again",
  };
  return labels[action] || action || "Updated";
}
