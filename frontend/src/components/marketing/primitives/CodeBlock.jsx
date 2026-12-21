import CopyButton from "./CopyButton";

const CodeBlock = ({ label, code, note }) => (
  <div className="min-w-0 max-w-full overflow-hidden rounded-onyx border border-[var(--onyx-line-strong)] bg-[var(--onyx-canvas)]">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--onyx-line)] px-3 py-2">
      <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
        {label}
      </span>
      <CopyButton text={code} label={label} />
    </div>
    <pre
      tabIndex={0}
      className="overflow-x-auto px-4 py-4 font-mono text-xs leading-relaxed text-[var(--onyx-bone)]"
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
