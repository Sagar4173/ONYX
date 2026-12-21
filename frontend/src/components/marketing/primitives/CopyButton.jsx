import { useEffect, useRef, useState } from "react";
import { CheckIcon, ClipboardDocumentIcon } from "@heroicons/react/24/outline";

export const COPY_FAILED_MESSAGE = "Copy failed — select the command to copy";

export const CopyButton = ({ text, label, className = "" }) => {
  const [status, setStatus] = useState("idle");
  const timerRef = useRef(null);

  useEffect(() => () => clearTimeout(timerRef.current), []);

  const handleCopy = async () => {
    clearTimeout(timerRef.current);
    try {
      if (!navigator.clipboard || typeof navigator.clipboard.writeText !== "function") {
        throw new Error("Clipboard API unavailable");
      }
      await navigator.clipboard.writeText(text);
      setStatus("copied");
      timerRef.current = setTimeout(() => setStatus("idle"), 2000);
    } catch {
      setStatus("failed");
    }
  };

  const copied = status === "copied";
  return (
    <span className={`inline-flex flex-wrap items-center gap-2 ${className}`}>
      <button
        type="button"
        onClick={handleCopy}
        aria-label={copied ? `Copied ${label}` : `Copy ${label}`}
        className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center gap-2 rounded-onyx border border-[var(--onyx-line-strong)] bg-[var(--onyx-raised)] px-3 font-mono text-[11px] uppercase tracking-[0.12em] text-[var(--onyx-bone)] transition-colors hover:border-[var(--onyx-brass)]"
      >
        {copied ? (
          <CheckIcon aria-hidden="true" className="h-4 w-4 text-[var(--onyx-jade)]" />
        ) : (
          <ClipboardDocumentIcon aria-hidden="true" className="h-4 w-4 text-[var(--onyx-brass)]" />
        )}
        {copied ? "Copied" : "Copy"}
      </button>
      <span
        role="status"
        aria-live="polite"
        className={
          status === "failed"
            ? "text-xs text-[var(--onyx-crimson)]"
            : "text-xs text-[var(--onyx-jade)]"
        }
      >
        {copied ? "Copied" : status === "failed" ? COPY_FAILED_MESSAGE : ""}
      </span>
    </span>
  );
};

export default CopyButton;
