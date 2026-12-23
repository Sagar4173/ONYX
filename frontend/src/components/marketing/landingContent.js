export const LEGACY_HASH_MAP = Object.freeze({
  features: "product",
  scanners: "coverage",
  integrations: "product",
  "why-onyx": "coverage",
  contact: "start",
});

export function mapLegacyHash(hash) {
  const raw = String(hash ?? "").replace(/^#/, "");
  return LEGACY_HASH_MAP[raw] ?? null;
}

export const HERO_COMMAND = "onyx scan";

export const heroFacts = [
  "14 scanner integrations",
  "gate-v1 · changed files only",
  "SARIF 2.1.0 export",
  "Self-hostable",
];

export const scannerCategories = ["SAST", "Secrets", "SCA", "Container", "DAST", "IaC"];

export const apertureActs = [
  {
    id: "signal",
    index: "01",
    stage: "SIGNAL",
    title: "Start with the source.",
    copy: "Point ONYX at a repository and branch. Connect GitHub read-only for private repositories, or supply a token only when the host requires one.",
    plate: "source",
    stillAlt:
      "Illustrative aperture lens closed over a dim source plane with repository fields in the Signal state.",
  },
  {
    id: "scan",
    index: "02",
    stage: "SCAN",
    title: "Fourteen integrations. One schema.",
    copy: "SAST, secrets, SCA, DAST, container, and IaC checks run in parallel. The backend image bundles all 14 tools; local hosts report missing binaries as skipped, never silently replaced.",
    plate: "scan",
    stillAlt: "Illustrative aperture lens opening across scanner progress rows in the Scan state.",
  },
  {
    id: "evidence",
    index: "03",
    stage: "EVIDENCE",
    title: "A finding keeps its receipt.",
    copy: "Scanner, rule, file and line, and CWE context stay attached to each finding. Human secret-response updates record the owner, evidence notes, and a separate audit event whose hash can be verified.",
    plate: "evidence",
    stillAlt:
      "Illustrative aperture lens fully open over code lines and three severity nodes in the Evidence state.",
  },
  {
    id: "gate",
    index: "04",
    stage: "GATE",
    title: "Only changed code can block a merge.",
    copy: "gate-v1 scans changed files, fails new critical and high findings by default, and exports SARIF 2.1.0. Validated local fixes are proposed, re-scanned, and restored if verification fails.",
    plate: "gate",
    stillAlt: "Illustrative aperture lens stopped down with a sealed brass ring in the Gate state.",
  },
];

export const productPlates = [
  {
    id: "source-first",
    type: "source",
    index: "01",
    eyebrow: "Source first",
    title: "Point ONYX at a repository.",
    copy: "New Project starts with repository URL, branch, visibility, and a deterministic category suggestion you can replace. Connect GitHub read-only for a searchable connected-repository picker; manual tokens stay available when the host requires them.",
  },
  {
    id: "evidence-attached",
    type: "evidence",
    index: "02",
    eyebrow: "Evidence attached",
    title: "A finding is more than a line number.",
    copy: "Scanner, rule, location, CWE, and compliance mappings stay attached to the finding. Secret responses move through five human states with an owner, bounded evidence notes, and a timeline; each response update records a separate hash-verifiable audit event. ONYX never validates, rotates, or revokes a credential.",
  },
  {
    id: "gate-workflow",
    type: "gate",
    index: "03",
    eyebrow: "Gate that fits the workflow",
    title: "A verdict where the work happens.",
    copy: "Use gate-v1 as a GitHub App check run, a GitHub Actions step, or the gate API. It scans changed files only, fails new critical and high findings by default, exports SARIF 2.1.0, proposes validated local fixes, and keeps hosted auto-fix approval-gated.",
  },
  {
    id: "safe-defaults",
    type: "mechanics",
    index: "04",
    eyebrow: "Safe defaults, honest limits",
    title: "Security we can defend.",
    copy: "API tokens are SHA-256 hashed, scoped, and optionally IP-allowlisted; stored integration credentials use enc:v1 field encryption and Jira URLs pass an SSRF guard. GitHub OAuth is optional and read-only in how ONYX uses it; AI narrative is optional with deterministic scores in code and graceful fallback.",
  },
];

export const honestLimits = [
  "Missing scanner binaries are skipped and omitted from scanners_used.",
  "If no scanner is available, the scan records an error and exits 2 unless --allow-scan-errors is used; the PR gate fails closed by default.",
  "Local fixes are validated by re-scan and optional tests; dependency findings are not edited locally.",
  "AI narratives and enrichment are optional and provider-dependent; deterministic risk/security scores stay in code.",
];

export const aggregateFields = [
  { key: "total_scans", label: "Scans completed" },
  { key: "total_vulnerabilities", label: "Findings recorded" },
  { key: "total_users", label: "Registered users" },
  { key: "uptime_percentage", label: "Platform uptime", suffix: "%" },
];

export const frameworkDisclaimer =
  "Mapped controls support your own review and reporting. They are not a certification, audit opinion, or compliance guarantee.";
