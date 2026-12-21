import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { fieldManualIntents } from "../fieldManualData";
import { CodeBlock, SectionIntro } from "../primitives";

const FieldManualSection = () => {
  const [activeId, setActiveId] = useState(fieldManualIntents[0].id);
  const tabRefs = useRef({});
  const active =
    fieldManualIntents.find((intent) => intent.id === activeId) ?? fieldManualIntents[0];

  const activate = (intent) => {
    setActiveId(intent.id);
    tabRefs.current[intent.id]?.focus();
  };

  const onKeyDown = (event, index) => {
    const lastIndex = fieldManualIntents.length - 1;
    let nextIndex = null;
    if (event.key === "ArrowDown" || event.key === "ArrowRight") {
      nextIndex = index === lastIndex ? 0 : index + 1;
    }
    if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
      nextIndex = index === 0 ? lastIndex : index - 1;
    }
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = lastIndex;
    if (event.key === "Escape") {
      event.preventDefault();
      tabRefs.current[activeId]?.focus();
      return;
    }
    if (nextIndex === null) return;
    event.preventDefault();
    activate(fieldManualIntents[nextIndex]);
  };

  return (
    <section
      id="field-manual"
      aria-labelledby="field-manual-title"
      className="onyx-paper py-24 md:py-32"
    >
      <div className="mx-auto max-w-[1320px] px-6">
        <SectionIntro
          eyebrow="FIELD MANUAL / EDITION 01"
          title="Run ONYX anywhere."
          titleId="field-manual-title"
          intro="Six paths from a local checkout to a gated merge. Every command is copyable."
          meta="Fixed commands · no API data interpolated"
          tone="paper"
        />

        <div className="mt-12 grid gap-8 lg:grid-cols-[0.82fr_1.18fr] lg:gap-12">
          <div
            role="tablist"
            aria-label="Field Manual intents"
            aria-orientation="vertical"
            className="grid grid-cols-2 gap-2 lg:grid-cols-1 lg:gap-0 lg:border-t lg:border-[var(--onyx-ink-line)]"
          >
            {fieldManualIntents.map((intent, index) => {
              const selected = intent.id === activeId;
              return (
                <button
                  key={intent.id}
                  ref={(node) => {
                    tabRefs.current[intent.id] = node;
                  }}
                  type="button"
                  role="tab"
                  id={`intent-tab-${intent.id}`}
                  aria-label={intent.label}
                  aria-selected={selected}
                  aria-controls={`intent-panel-${intent.id}`}
                  tabIndex={selected ? 0 : -1}
                  onClick={() => activate(intent)}
                  onKeyDown={(event) => onKeyDown(event, index)}
                  className={`min-h-[44px] border p-3 text-left transition-colors lg:border-x-0 lg:border-t-0 lg:border-b ${
                    selected
                      ? "border-[var(--onyx-ink)] bg-[var(--onyx-ink)] text-[var(--onyx-paper)]"
                      : "border-[var(--onyx-ink-line)] bg-transparent text-[var(--onyx-ink)] hover:bg-[var(--onyx-paper-raised)]"
                  }`}
                >
                  <span className="font-mono text-[9px] uppercase tracking-[0.14em] opacity-70">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="mt-1 block text-sm font-medium">{intent.label}</span>
                  <span className="mt-1 hidden text-[11px] leading-snug opacity-70 lg:block">
                    {intent.role}
                  </span>
                </button>
              );
            })}
          </div>

          <div
            role="tabpanel"
            id={`intent-panel-${active.id}`}
            aria-labelledby={`intent-tab-${active.id}`}
            className="paper-card min-w-0 p-5 md:p-8"
          >
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass-ink)]">
              {active.label} / {active.role}
            </p>
            <h3 className="mt-4 font-display text-3xl leading-[1.02] tracking-tight text-[var(--onyx-ink)] md:text-4xl">
              {active.title}
            </h3>
            <p className="mt-4 max-w-[62ch] text-sm leading-relaxed text-[var(--onyx-ink-muted)]">
              {active.description}
            </p>

            <div className="mt-6 border-t border-[var(--onyx-ink-line)] pt-5">
              <h4 className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-brass-ink)]">
                Before you run it
              </h4>
              <ul className="mt-3 space-y-2">
                {active.prerequisites.map((item) => (
                  <li
                    key={item}
                    className="flex gap-2 text-xs leading-relaxed text-[var(--onyx-ink-muted)]"
                  >
                    <span
                      aria-hidden="true"
                      className="mt-2 h-px w-3 flex-shrink-0 bg-[var(--onyx-brass-ink)]"
                    />
                    {item}
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-6 space-y-4">
              {active.commands.map((command) => (
                <CodeBlock
                  key={command.id}
                  label={command.label}
                  code={command.code}
                  note={command.note}
                />
              ))}
            </div>

            <div className="mt-6 border-t border-[var(--onyx-ink-line)] pt-4">
              <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--onyx-brass-ink)]">
                Expected outcome
              </p>
              <p className="mt-2 text-xs leading-relaxed text-[var(--onyx-ink-muted)]">
                {active.outcome}
              </p>
            </div>

            <div className="mt-5 flex flex-wrap gap-x-5 gap-y-2">
              {active.docsHrefs.map((link) => (
                <Link
                  key={link.href}
                  to={link.href}
                  className="inline-flex min-h-[44px] items-center gap-2 text-sm font-medium text-[var(--onyx-brass-ink)] underline decoration-[var(--onyx-ink-line)] underline-offset-4 hover:decoration-[var(--onyx-brass-ink)]"
                >
                  {link.label}
                  <ArrowRightIcon aria-hidden="true" className="h-3.5 w-3.5" />
                </Link>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
};

export default FieldManualSection;
