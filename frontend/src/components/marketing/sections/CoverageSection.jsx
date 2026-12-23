import { useEffect, useState } from "react";
import { complianceFrameworks, scanners } from "../landingPageData";
import {
  aggregateFields,
  frameworkDisclaimer,
  honestLimits,
  scannerCategories,
} from "../landingContent";
import { SectionIntro } from "../primitives";

const RUNTIME_LABELS = {
  Semgrep: "Bundled in Docker image",
  Bandit: "Ships with backend",
  CodeQL: "Bundled in Docker image",
  "AI App Security": "Ships with backend",
  GitLeaks: "Bundled in Docker image",
  "Detect Secrets": "Ships with backend",
  SOPS: "Bundled in Docker image",
  Safety: "Ships with backend",
  "Dependency Governance": "Ships with backend",
  Trivy: "Bundled in Docker image",
  "OWASP ZAP": "Bundled in Docker image",
  Nuclei: "Bundled in Docker image",
  Checkov: "Bundled in Docker image",
  Lynis: "Bundled in Docker image",
};

const formatValue = (key, value) => {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number) || number === 0) return "—";
  if (key === "uptime_percentage") {
    return `${number.toLocaleString("en-US", { maximumFractionDigits: 1 })}%`;
  }
  return number.toLocaleString("en-US");
};

const CoverageSection = () => {
  const [stats, setStats] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    fetch("/api/stats/public", { signal: controller.signal, credentials: "omit" })
      .then((response) => {
        if (!response.ok) throw new Error("Stats unavailable");
        return response.json();
      })
      .then((data) => {
        if (mounted) setStats(data);
      })
      .catch(() => {
        if (mounted) setStats(null);
      });
    return () => {
      mounted = false;
      controller.abort();
    };
  }, []);

  return (
    <section
      id="coverage"
      aria-labelledby="coverage-title"
      className="border-b border-[var(--onyx-line)] py-24 md:py-32"
    >
      <div className="mx-auto max-w-[1320px] px-6">
        <SectionIntro
          eyebrow="COVERAGE & LIMITS"
          title="Fourteen integrations. No black boxes."
          titleId="coverage-title"
          intro="All 14 tools are bundled in the backend image; the hosted stack enables all 14, while local CLI scans use tools on PATH."
          meta="Availability verified against backend scanner registration"
        />

        <div className="mt-14 grid gap-px overflow-hidden border-y border-[var(--onyx-line)] bg-[var(--onyx-line)] md:grid-cols-2 lg:grid-cols-3">
          {scannerCategories.map((category) => (
            <div key={category} className="bg-[var(--onyx-canvas)] p-5">
              <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
                {category}
              </h3>
              <ul className="mt-4 space-y-3">
                {scanners
                  .filter((scanner) => scanner.category === category)
                  .map((scanner) => (
                    <li key={scanner.name} className="border-t border-[var(--onyx-line)] pt-3">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="text-sm text-[var(--onyx-bone)]">{scanner.name}</span>
                        <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
                          {RUNTIME_LABELS[scanner.name]}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] leading-relaxed text-[var(--onyx-fog)]">
                        {scanner.what}
                      </p>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </div>

        <div className="mt-16 grid gap-12 lg:grid-cols-[1fr_0.9fr]">
          <div>
            <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
              Honest limits
            </h3>
            <ul className="mt-4 border-t border-[var(--onyx-line)]">
              {honestLimits.map((limit) => (
                <li
                  key={limit}
                  className="border-b border-[var(--onyx-line)] py-3 text-sm leading-relaxed text-[var(--onyx-fog)]"
                >
                  {limit}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
              Framework mappings
            </h3>
            <ul className="mt-4 grid grid-cols-2 gap-px border border-[var(--onyx-line)] bg-[var(--onyx-line)]">
              {complianceFrameworks.map((framework) => (
                <li
                  key={framework.name}
                  className="bg-[var(--onyx-canvas)] px-3 py-3 font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]"
                >
                  {framework.name}
                </li>
              ))}
            </ul>
            <p className="mt-4 text-xs leading-relaxed text-[var(--onyx-fog)]">
              {frameworkDisclaimer}
            </p>
          </div>
        </div>

        <div className="mt-16 border border-[var(--onyx-line-strong)]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--onyx-line)] px-4 py-3">
            <h3 className="font-mono text-[10px] uppercase tracking-[0.16em] text-[var(--onyx-brass)]">
              Public instance / live aggregate
            </h3>
            <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
              GET /api/stats/public
            </span>
          </div>
          <dl className="grid grid-cols-2 md:grid-cols-4">
            {aggregateFields.map((field) => (
              <div
                key={field.key}
                className="border-b border-[var(--onyx-line)] p-4 last:border-b-0 md:border-b-0 md:border-r md:last:border-r-0"
              >
                <dt className="font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]">
                  {field.label}
                </dt>
                <dd className="mt-2 font-display text-3xl tracking-tight text-[var(--onyx-bone)]">
                  {formatValue(field.key, stats?.[field.key])}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
};

export default CoverageSection;
