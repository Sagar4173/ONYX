const rowClass =
  "flex items-baseline justify-between gap-3 border-b border-[var(--onyx-line)] py-2 last:border-0";
const labelClass = "font-mono text-[9px] uppercase tracking-[0.12em] text-[var(--onyx-fog)]";
const valueClass = "text-right text-[11px] text-[var(--onyx-bone)]";

const scanRows = [
  { name: "Semgrep", state: "Running", tone: "text-[var(--onyx-brass)]" },
  { name: "Bandit", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "CodeQL", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "Detect Secrets", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "Trivy", state: "Completed", tone: "text-[var(--onyx-jade)]" },
  { name: "OWASP ZAP", state: "Completed", tone: "text-[var(--onyx-jade)]" },
];

export const SourcePlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        NEW PROJECT / SOURCE
      </span>
      <span className="rounded-full border border-[var(--onyx-jade)]/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-jade)]">
        Read-only
      </span>
    </div>
    <div>
      <div className={rowClass}>
        <span className={labelClass}>Repository</span>
        <span className={valueClass}>github.com/acme/app</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Branch</span>
        <span className={valueClass}>main</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Visibility</span>
        <span className={valueClass}>Private</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>GitHub connection</span>
        <span className={valueClass}>Connected · read-only</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Category</span>
        <span className={valueClass}>Web application · suggested</span>
      </div>
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      Manual token entry remains when OAuth is not configured.
    </p>
  </div>
);

export const ScanPlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        SCAN / PARALLEL RUN
      </span>
      <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
        6 of 14 shown
      </span>
    </div>
    <div>
      {scanRows.map((scanner) => (
        <div key={scanner.name} className={rowClass}>
          <span className="text-[11px] text-[var(--onyx-bone)]">{scanner.name}</span>
          <span className={`font-mono text-[9px] uppercase tracking-[0.08em] ${scanner.tone}`}>
            {scanner.state}
          </span>
        </div>
      ))}
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      Bundled scanners run in the hosted stack; the local CLI reports missing tools as skipped,
      never replaced.
    </p>
  </div>
);

export const EvidencePlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        FINDING / EVIDENCE
      </span>
      <span className="rounded-full border border-[var(--onyx-crimson)]/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-crimson)]">
        High
      </span>
    </div>
    <dl>
      <div className={rowClass}>
        <dt className={labelClass}>scanner</dt>
        <dd className={valueClass}>semgrep</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>rule</dt>
        <dd className={valueClass}>python.lang.security.audit</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>file_path:line</dt>
        <dd className={valueClass}>app/auth.py:42</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>cwe_id</dt>
        <dd className={valueClass}>CWE-89</dd>
      </div>
      <div className={rowClass}>
        <dt className={labelClass}>severity</dt>
        <dd className={valueClass}>high</dd>
      </div>
    </dl>
    <div className="mt-3 border-t border-[var(--onyx-line)] pt-2">
      <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-brass)]">
        audit_event · SECRET_RESPONSE_UPDATED
      </p>
      <p className="mt-1 font-mono text-[9px] text-[var(--onyx-fog)]">
        hash 9f2a…c41d · sample data
      </p>
    </div>
  </div>
);

export const GatePlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        GATE / gate-v1
      </span>
      <span className="rounded-full border border-[var(--onyx-crimson)]/30 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-crimson)]">
        Failed
      </span>
    </div>
    <div>
      <div className={rowClass}>
        <span className={labelClass}>changed_files</span>
        <span className={valueClass}>12</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>new_by_severity</span>
        <span className={valueClass}>critical 1 · high 2</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>gate_id</span>
        <span className={valueClass}>gate_7f3c…</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>status</span>
        <span className={valueClass}>failed</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>SARIF</span>
        <span className={valueClass}>onyx.sarif · 2.1.0</span>
      </div>
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      Changed files only · fails new critical and high findings by default.
    </p>
  </div>
);

export const MechanicsPlate = () => (
  <div className="w-full">
    <div className="mb-3 flex items-center justify-between gap-3">
      <span className="font-mono text-[9px] uppercase tracking-[0.14em] text-[var(--onyx-brass)]">
        MECHANICS / SPEC SHEET
      </span>
      <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
        verified
      </span>
    </div>
    <div>
      <div className={rowClass}>
        <span className={labelClass}>API tokens</span>
        <span className={valueClass}>SHA-256 hash + scopes</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Integration credentials</span>
        <span className={valueClass}>enc:v1 field encryption</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>Jira URLs</span>
        <span className={valueClass}>SSRF-validated</span>
      </div>
      <div className={rowClass}>
        <span className={labelClass}>GitHub OAuth</span>
        <span className={valueClass}>Optional · read-only use</span>
      </div>
    </div>
    <p className="mt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--onyx-fog)]">
      AI narrative is optional; deterministic scores stay in code.
    </p>
  </div>
);
