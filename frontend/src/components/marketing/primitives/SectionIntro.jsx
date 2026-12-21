const SectionIntro = ({ eyebrow, title, titleId, intro, meta, tone = "dark", className = "" }) => {
  const paper = tone === "paper";
  return (
    <div className={`max-w-3xl ${className}`}>
      <p
        className={`font-mono text-[10px] uppercase tracking-[0.16em] ${
          paper ? "text-[var(--onyx-brass-ink)]" : "text-[var(--onyx-brass)]"
        }`}
      >
        {eyebrow}
      </p>
      <h2
        id={titleId}
        className={`mt-4 font-display text-[clamp(2.25rem,4.5vw,4rem)] leading-[0.98] tracking-tight ${
          paper ? "text-[var(--onyx-ink)]" : "text-[var(--onyx-bone)]"
        }`}
      >
        {title}
      </h2>
      {intro ? (
        <p
          className={`mt-5 max-w-[62ch] text-[15px] leading-relaxed md:text-base ${
            paper ? "text-[var(--onyx-ink-muted)]" : "text-[var(--onyx-fog)]"
          }`}
        >
          {intro}
        </p>
      ) : null}
      {meta ? (
        <p
          className={`mt-3 font-mono text-[10px] uppercase tracking-[0.12em] ${
            paper ? "text-[var(--onyx-ink-muted)]" : "text-[var(--onyx-fog)]"
          }`}
        >
          {meta}
        </p>
      ) : null}
    </div>
  );
};

export default SectionIntro;
