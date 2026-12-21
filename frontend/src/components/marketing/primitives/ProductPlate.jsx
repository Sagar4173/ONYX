import InstrumentFrame from "./InstrumentFrame";

const ProductPlate = ({
  label,
  children,
  caption,
  showNote = true,
  compact = false,
  className = "",
}) => (
  <figure className={className}>
    <InstrumentFrame label={label} square={!compact}>
      <div
        className={`flex h-full w-full items-center justify-center ${
          compact ? "px-3 py-2.5" : "p-4"
        }`}
      >
        {children}
      </div>
    </InstrumentFrame>
    <figcaption
      className={`flex flex-wrap items-baseline justify-between gap-2 px-1 ${
        compact ? "mt-2" : "mt-3"
      }`}
    >
      {caption ? (
        <span className="text-sm text-[var(--onyx-bone)]">{caption}</span>
      ) : (
        <span aria-hidden="true" />
      )}
      {showNote ? (
        <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
          Illustrative product views · sample data
        </span>
      ) : null}
    </figcaption>
  </figure>
);

export default ProductPlate;
