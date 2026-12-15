import { useCallback, useEffect, useState } from "react";
import {
  ArrowTopRightOnSquareIcon,
  ClockIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";

import { getApiErrorMessage } from "../../services/api";
import { Modal } from "../ui/StyleComponents";
import {
  eventLabel,
  formatDetectionStatus,
  formatEventTime,
  nextResponseStatuses,
  requiresNote,
  responseStatusMeta,
} from "./secretResponseHelpers";

const INPUT_CLASSES =
  "w-full rounded-onyx border border-gray-800 bg-[#0b0c0d] px-3 py-2 text-sm text-gray-200 placeholder:text-gray-600 focus:border-brass-400/50 focus:outline-none focus:ring-1 focus:ring-brass-400/30";

const LABEL_CLASSES = "mb-1.5 block font-mono text-[9px] uppercase tracking-wider text-gray-500";

const detectionStyles = {
  active: "border-red-500/25 bg-red-500/[0.07] text-red-300",
  resolved: "border-green-500/25 bg-green-500/[0.07] text-green-400",
  dismissed: "border-gray-700 bg-gray-800/40 text-gray-400",
};

function DetectionBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${
        detectionStyles[status] || detectionStyles.dismissed
      }`}
    >
      {formatDetectionStatus(status)}
    </span>
  );
}

function ResponseBadge({ status }) {
  const meta = responseStatusMeta(status);
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider ${meta.className}`}
    >
      {meta.label}
    </span>
  );
}

function LoadingState() {
  return (
    <div className="flex items-center justify-center py-16">
      <div className="h-6 w-6 animate-spin rounded-full border border-gray-800 border-t-brass-400" />
      <span className="sr-only">Loading secret response</span>
    </div>
  );
}

export default function SecretResponseModal({
  isOpen,
  onClose,
  detail,
  isLoading = false,
  error = null,
  canRespond = false,
  onSubmit,
  isPending = false,
}) {
  const record = detail?.record;
  const response = detail?.response;
  const guidance = detail?.guidance;
  const currentStatus = response?.status || "needs_review";
  const allowedStatuses = nextResponseStatuses(currentStatus);
  const statusOptions = Array.from(new Set([...allowedStatuses, currentStatus]));
  const effectiveCanRespond = Boolean(canRespond);

  const [status, setStatus] = useState(allowedStatuses[0] || currentStatus);
  const [owner, setOwner] = useState("");
  const [note, setNote] = useState("");
  const [reference, setReference] = useState("");
  const [formError, setFormError] = useState("");

  useEffect(() => {
    if (!isOpen) return;
    setStatus(nextResponseStatuses(currentStatus)[0] || currentStatus);
    setOwner(response?.owner || "");
    setNote("");
    setReference("");
    setFormError("");
  }, [isOpen, record?.id, currentStatus, response?.status, response?.owner, response?.revision]);

  const resetAndClose = useCallback(() => {
    setFormError("");
    onClose();
  }, [onClose]);

  const validate = () => {
    const trimmedNote = note.trim();
    const trimmedReference = reference.trim();
    const trimmedOwner = owner.trim();

    if (requiresNote(status) && status !== currentStatus && trimmedNote.length < 5) {
      return "Add a note of at least 5 characters explaining the decision.";
    }
    if (status === currentStatus && !trimmedNote && !trimmedReference && !trimmedOwner) {
      return "Add a note, owner, or reference so the update records evidence.";
    }
    if (trimmedReference) {
      let parsed;
      try {
        parsed = new URL(trimmedReference);
      } catch {
        return "The reference must be a full http or https URL.";
      }
      if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname) {
        return "The reference must be a full http or https URL.";
      }
      if (parsed.username || parsed.password) {
        return "The reference must not contain embedded credentials.";
      }
    }
    return "";
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const validationError = validate();
    if (validationError) {
      setFormError(validationError);
      return;
    }
    setFormError("");
    onSubmit({
      status,
      note: note.trim() || undefined,
      reference: reference.trim() || undefined,
      owner: owner.trim() || undefined,
    });
  };

  const rotatedButActive = response?.status === "rotated" && record?.status === "active";

  return (
    <Modal isOpen={isOpen} onClose={resetAndClose} title="Secret response" size="xl">
      {isLoading ? (
        <LoadingState />
      ) : error && !record ? (
        <div className="flex items-start gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-4 text-sm text-red-300">
          <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
          <span>{getApiErrorMessage(error, "Failed to load secret record")}</span>
        </div>
      ) : !record ? (
        <p className="py-10 text-center text-sm text-gray-500">Secret record not found.</p>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-lg font-semibold text-white">
                {record.secret_type || "Detected secret"}
              </h3>
              <p className="mt-1 font-mono text-[11px] text-gray-400">
                {record.file_path}
                {record.line_number ? `:${record.line_number}` : ""}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <DetectionBadge status={record.status} />
              <ResponseBadge status={currentStatus} />
            </div>
          </div>

          {rotatedButActive && (
            <div className="flex items-start gap-2 rounded-onyx border border-orange-500/25 bg-orange-500/[0.06] p-3 text-sm text-orange-200">
              <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
              <span>
                This response says the credential was rotated, but the string is still detected in
                the repository. Remove it from source and history if the detection is still real.
              </span>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4 sm:grid-cols-4">
            <div>
              <div className="font-mono text-[9px] uppercase tracking-wider text-gray-500">
                Detection
              </div>
              <div className="mt-1 text-sm text-gray-200">
                {formatDetectionStatus(record.status)}
              </div>
            </div>
            <div>
              <div className="font-mono text-[9px] uppercase tracking-wider text-gray-500">
                Seen
              </div>
              <div className="mt-1 text-sm text-gray-200">{record.appearance_count || 1}x</div>
            </div>
            <div>
              <div className="font-mono text-[9px] uppercase tracking-wider text-gray-500">
                Last seen
              </div>
              <div className="mt-1 text-sm text-gray-200">
                {formatEventTime(record.last_seen_at)}
              </div>
            </div>
            <div>
              <div className="font-mono text-[9px] uppercase tracking-wider text-gray-500">
                Owner
              </div>
              <div className="mt-1 truncate text-sm text-gray-200">
                {response?.owner || "Unassigned"}
              </div>
            </div>
          </div>

          {guidance && (
            <details className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4">
              <summary className="cursor-pointer list-none text-sm font-medium text-brass-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40">
                Rotation guidance: {guidance.title}
              </summary>
              <div className="mt-3 space-y-3">
                <p className="text-xs leading-relaxed text-gray-400">{guidance.summary}</p>
                <ol className="space-y-2.5">
                  {(guidance.steps || []).map((step, index) => (
                    <li key={step.title} className="flex gap-3">
                      <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-brass-500/30 bg-brass-500/[0.08] font-mono text-[10px] text-brass-200">
                        {index + 1}
                      </span>
                      <div>
                        <div className="text-xs font-medium text-gray-200">{step.title}</div>
                        <p className="mt-0.5 text-xs leading-relaxed text-gray-500">{step.body}</p>
                      </div>
                    </li>
                  ))}
                </ol>
                {guidance.provider_url && (
                  <a
                    href={guidance.provider_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-brass-300 underline-offset-2 hover:text-brass-200 hover:underline"
                  >
                    Provider documentation
                    <ArrowTopRightOnSquareIcon className="h-3.5 w-3.5" />
                  </a>
                )}
                <div className="flex items-start gap-2 border-t border-gray-800/80 pt-3 text-[11px] leading-relaxed text-gray-500">
                  <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{guidance.disclaimer}</span>
                </div>
              </div>
            </details>
          )}

          {effectiveCanRespond ? (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="flex items-center gap-2">
                <ShieldCheckIcon className="h-4 w-4 text-brass-300" />
                <h4 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                  Record response
                </h4>
              </div>

              {error && (
                <div className="flex items-start gap-2 rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-3 text-sm text-red-300">
                  <ExclamationTriangleIcon className="mt-0.5 h-5 w-5 shrink-0" />
                  <span>{getApiErrorMessage(error, "Failed to save the response")}</span>
                </div>
              )}

              {formError && (
                <div className="rounded-onyx border border-red-500/25 bg-red-500/[0.06] p-3 text-sm text-red-300">
                  {formError}
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="secret-response-status" className={LABEL_CLASSES}>
                    Response state
                  </label>
                  <select
                    id="secret-response-status"
                    value={status}
                    onChange={(event) => setStatus(event.target.value)}
                    className={INPUT_CLASSES}
                  >
                    {statusOptions.map((value) => (
                      <option key={value} value={value}>
                        {responseStatusMeta(value).label}
                        {value === currentStatus ? " (add evidence)" : ""}
                      </option>
                    ))}
                  </select>
                  <p className="mt-1 text-[11px] text-gray-500">
                    {responseStatusMeta(status).description}
                  </p>
                </div>
                <div>
                  <label htmlFor="secret-response-owner" className={LABEL_CLASSES}>
                    Owner
                  </label>
                  <input
                    id="secret-response-owner"
                    type="text"
                    maxLength={200}
                    value={owner}
                    onChange={(event) => setOwner(event.target.value)}
                    placeholder="Platform team"
                    className={INPUT_CLASSES}
                  />
                </div>
              </div>

              <div>
                <label htmlFor="secret-response-note" className={LABEL_CLASSES}>
                  Evidence note
                  {requiresNote(status) && status !== currentStatus ? " (required)" : ""}
                </label>
                <textarea
                  id="secret-response-note"
                  rows={3}
                  maxLength={2000}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                  placeholder="What was verified, where the credential was rotated, and who confirmed it."
                  className={INPUT_CLASSES}
                />
                <p className="mt-1 text-[11px] text-orange-300/80">
                  Never paste the secret value. Describe the action instead.
                </p>
              </div>

              <div>
                <label htmlFor="secret-response-reference" className={LABEL_CLASSES}>
                  Evidence reference URL
                </label>
                <input
                  id="secret-response-reference"
                  type="url"
                  maxLength={2048}
                  value={reference}
                  onChange={(event) => setReference(event.target.value)}
                  placeholder="https://provider.example/audit/123"
                  className={INPUT_CLASSES}
                />
                <p className="mt-1 text-[11px] text-gray-500">
                  Optional. ONYX never opens or fetches this URL from the server.
                </p>
              </div>

              <div className="flex justify-end gap-2 border-t border-gray-800/80 pt-4">
                <button
                  type="button"
                  onClick={resetAndClose}
                  className="rounded-onyx border border-gray-800 bg-[#0b0c0d] px-4 py-2 text-sm text-gray-300 transition-colors hover:border-gray-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-400/40"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isPending}
                  className="rounded-onyx bg-brass-400 px-4 py-2 text-sm font-medium text-gray-950 transition-colors hover:bg-brass-300 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-brass-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b0c0d]"
                >
                  {isPending ? "Saving..." : "Save response"}
                </button>
              </div>
            </form>
          ) : (
            <div className="flex items-start gap-2 rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4 text-sm text-gray-400">
              <InformationCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-gray-500" />
              <span>
                You can review this secret and its timeline, but only an admin, security manager, or
                the project owner can record a response.
              </span>
            </div>
          )}

          <div>
            <div className="mb-3 flex items-center gap-2">
              <ClockIcon className="h-4 w-4 text-brass-300" />
              <h4 className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                Timeline
              </h4>
            </div>
            {(response?.events || []).length === 0 ? (
              <p className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-4 text-sm text-gray-500">
                No response events yet.
              </p>
            ) : (
              <ol className="space-y-3">
                {[...(response?.events || [])].reverse().map((event, index) => (
                  <li
                    key={`${event.at}-${event.action}-${index}`}
                    className="rounded-onyx border border-gray-800 bg-[#0b0c0d] p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-medium text-gray-200">
                        {eventLabel(event.action)}
                      </span>
                      <span className="font-mono text-[10px] text-gray-500">
                        {formatEventTime(event.at)}
                      </span>
                    </div>
                    <div className="mt-1 text-[11px] text-gray-500">
                      {event.actor_type === "system"
                        ? event.actor_name || "ONYX scanner"
                        : event.actor_name || "Unknown user"}
                      {event.from_status && event.to_status
                        ? ` · ${event.from_status} → ${event.to_status}`
                        : ""}
                    </div>
                    {event.note && (
                      <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-gray-300">
                        {event.note}
                      </p>
                    )}
                    {event.owner && (
                      <p className="mt-1 text-[11px] text-gray-500">Owner: {event.owner}</p>
                    )}
                    {event.reference && (
                      <a
                        href={event.reference}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1 inline-flex items-center gap-1 text-[11px] text-brass-300 underline-offset-2 hover:text-brass-200 hover:underline"
                      >
                        Evidence reference
                        <ArrowTopRightOnSquareIcon className="h-3 w-3" />
                      </a>
                    )}
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
