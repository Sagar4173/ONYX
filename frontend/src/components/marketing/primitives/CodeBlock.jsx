import CopyButton from "./CopyButton";

const CodeBlock = ({ label, code, note }) => (
  <div className="min-w-0 max-w-full overflow-hidden rounded-onyx border border-[var(--onyx-line-strong)] bg-[var(--onyx-canvas)]">
    <div className="flex items-center justify-between gap-2 border-b border-[var(--onyx-line)] px-3 py-2">
      <span className="min-w-0 break-words font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
        {label}
      </span>
      <CopyButton text={code} label={label} className="shrink-0" />
    </div>
    <pre
      tabIndex={0}
      className="min-w-0 whitespace-pre-wrap break-words px-3 py-3 font-mono text-[11px] leading-relaxed text-[var(--onyx-bone)] [overflow-wrap:anywhere] sm:px-4 sm:py-4 sm:text-xs"
    >
      <code>{code}</code>
    </pre>
    {note ? (
      <p className="border-t border-[var(--onyx-line)] px-4 py-3 text-xs text-[var(--onyx-fog)]">
        {note}
      </p>
    ) : null}
  </div>
);

export default CodeBlock;
