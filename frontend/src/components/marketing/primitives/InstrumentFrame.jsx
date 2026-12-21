const corners = [
  "left-2 top-2 border-l border-t",
  "right-2 top-2 border-r border-t",
  "bottom-2 left-2 border-b border-l",
  "bottom-2 right-2 border-b border-r",
];

const InstrumentFrame = ({ label, children, className = "", square = true }) => (
  <div
    className={`relative rounded-panel border border-[var(--onyx-line-strong)] bg-[var(--onyx-surface)] ${
      square ? "p-3" : "p-2.5"
    } ${className}`}
  >
    <div className={`flex items-center gap-3 px-1 ${square ? "mb-3" : "mb-2"}`}>
      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        {label}
      </span>
      <span aria-hidden="true" className="h-px flex-1 bg-[var(--onyx-line)]" />
    </div>
    <div
      className={`relative overflow-hidden rounded-onyx border border-[var(--onyx-line)] bg-[var(--onyx-canvas)] ${
        square ? "aspect-square" : ""
      }`}
    >
      {children}
    </div>
    {corners.map((corner) => (
      <span
        key={corner}
        aria-hidden="true"
        className={`pointer-events-none absolute h-2.5 w-2.5 border-[var(--onyx-brass)]/60 ${corner}`}
      />
    ))}
  </div>
);

export default InstrumentFrame;
