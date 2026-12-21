import InstrumentFrame from "./InstrumentFrame";

const ProductPlate = ({ label, children, caption, showNote = true, className = "" }) => (
  <figure className={className}>
    <InstrumentFrame label={label}>
      <div className="flex h-full w-full items-center justify-center p-4">{children}</div>
    </InstrumentFrame>
    <figcaption className="mt-3 flex flex-wrap items-baseline justify-between gap-2 px-1">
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
