import { Link } from "react-router-dom";
import { ArrowRightIcon } from "@heroicons/react/24/outline";
import { fieldManualIntents } from "../fieldManualData";
import { CodeBlock } from "../primitives";

const QuickStartSection = () => (
  <section
    id="quick-start"
    aria-labelledby="quick-start-title"
    className="onyx-paper scroll-mt-24 border-b border-[var(--onyx-ink-line)] py-14"
  >
    <div className="mx-auto max-w-6xl px-6">
      <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass-ink)]">
        QUICK START / CHOOSE YOUR PATH
      </p>
      <h2
        id="quick-start-title"
        className="mt-3 font-display text-3xl leading-[1.02] tracking-tight text-[var(--onyx-ink)] md:text-4xl"
      >
        Start from the path you are on.
      </h2>

      <div className="mt-8 grid gap-px overflow-hidden border border-[var(--onyx-ink-line)] bg-[var(--onyx-ink-line)] md:grid-cols-2">
        {fieldManualIntents.map((intent) => {
          const primary = intent.commands[0];
          return (
            <article key={intent.id} className="min-w-0 bg-[var(--onyx-paper-raised)] p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="font-display text-xl tracking-tight text-[var(--onyx-ink)]">
                  {intent.title}
                </h3>
                <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-brass-ink)]">
                  {intent.label}
                </span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-[var(--onyx-ink-muted)]">
                {intent.role}
              </p>
              <div className="mt-4">
                <CodeBlock label={primary.label} code={primary.code} />
              </div>
              <div className="mt-3 flex flex-wrap gap-x-4">
                {intent.docsHrefs.map((link) => (
                  <Link
                    key={link.href}
                    to={link.href}
                    className="inline-flex min-h-[44px] items-center gap-1.5 text-xs font-medium text-[var(--onyx-brass-ink)] underline decoration-[var(--onyx-ink-line)] underline-offset-4"
                  >
                    {link.label}
                    <ArrowRightIcon aria-hidden="true" className="h-3 w-3" />
                  </Link>
                ))}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  </section>
);

export default QuickStartSection;
