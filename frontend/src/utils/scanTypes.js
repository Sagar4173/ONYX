export const PROJECT_SCANNER_CATEGORIES = [
  { key: "sast", label: "Code analysis", description: "Static application security testing" },
  { key: "secrets", label: "Secrets", description: "Credential and key detection" },
  {
    key: "dependency",
    label: "Dependencies & containers",
    description: "Vulnerable packages and filesystem artifacts",
  },
  { key: "iac", label: "Infrastructure as Code", description: "Cloud and configuration checks" },
  {
    key: "dast",
    label: "Dynamic testing (DAST)",
    description: "Requires an authorized target URL",
  },
];

export const PROJECT_SCAN_MODES = [
  {
    value: "repository",
    label: "Repository Scan",
    description: "Static analysis of a repository only. No running application is contacted.",
    requiresRepository: true,
    requiresDast: false,
  },
  {
    value: "live",
    label: "Live Application Scan",
    description:
      "Authorized Nuclei and OWASP ZAP testing of a live URL or public IP. No repository required.",
    requiresRepository: false,
    requiresDast: true,
  },
  {
    value: "full_assessment",
    label: "Full Security Assessment",
    description: "Repository analysis combined with authorized testing of the matching deployment.",
    requiresRepository: true,
    requiresDast: true,
  },
];

export const DAST_SCANNER_VALUES = ["nuclei", "zap"];
export const HOST_AUDIT_SCANNER_VALUES = ["lynis"];

const SCANNER_OPTIONS = [
  {
    value: "bandit",
    label: "Bandit",
    category: "sast",
    description: "Python security linter",
    available: true,
  },
  {
    value: "semgrep",
    label: "Semgrep",
    category: "sast",
    description: "Multi-language static analysis",
    available: true,
  },
  {
    value: "codeql",
    label: "CodeQL",
    category: "sast",
    description: "Semantic code analysis",
    available: true,
  },
  {
    value: "ai-app",
    label: "AI App Security",
    category: "sast",
    description: "OWASP LLM and MCP checks",
    available: true,
  },
  {
    value: "detect-secrets",
    label: "detect-secrets",
    category: "secrets",
    description: "Entropy-based secret detection",
    available: true,
  },
  {
    value: "gitleaks",
    label: "GitLeaks",
    category: "secrets",
    description: "Secret pattern and entropy scanning",
    available: true,
  },
  {
    value: "sops",
    label: "SOPS",
    category: "secrets",
    description: "Encrypted configuration audit",
    available: true,
  },
  {
    value: "safety",
    label: "Safety",
    category: "dependency",
    description: "Python dependency vulnerabilities",
    available: true,
  },
  {
    value: "dependency-governance",
    label: "Dependency Governance",
    category: "dependency",
    description: "Blocklists, licences, version policy",
    available: true,
  },
  {
    value: "trivy",
    label: "Trivy",
    category: "dependency",
    description: "Filesystem, container, and config scanning",
    available: true,
  },
  {
    value: "checkov",
    label: "Checkov",
    category: "iac",
    description: "Terraform, Kubernetes, and Dockerfile checks",
    available: true,
  },
  {
    value: "nuclei",
    label: "Nuclei",
    category: "dast",
    description: "Template-based target probing",
    available: true,
    requires: "dast",
    requirement: "Needs a public web app URL — enter it below when selected.",
  },
  {
    value: "zap",
    label: "OWASP ZAP",
    category: "dast",
    description: "Web application dynamic scanner",
    available: true,
    requires: "dast",
    requirement: "Needs a public web app URL — enter it below when selected.",
  },
  {
    value: "lynis",
    label: "Lynis",
    category: "iac",
    description: "Host hardening audit",
    available: true,
    requires: "host_audit",
    requirement: "Audits the ONYX server OS; needs the host-audit opt-in below.",
  },
];

export const PROJECT_SCANNER_OPTIONS = SCANNER_OPTIONS.map((scanner) => ({
  ...scanner,
  categoryLabel:
    PROJECT_SCANNER_CATEGORIES.find((category) => category.key === scanner.category)?.label ||
    scanner.category,
}));

export const PROJECT_AVAILABLE_SCANNERS = PROJECT_SCANNER_OPTIONS.filter(
  (scanner) => scanner.available
);
export const PROJECT_DEFAULT_SCANNERS = ["bandit", "ai-app", "detect-secrets", "safety"];
export const PROJECT_DEFAULT_DAST_SCANNERS = ["nuclei", "zap"];
export const PROJECT_SCANNER_OPTION_MAP = Object.fromEntries(
  PROJECT_SCANNER_OPTIONS.map((scanner) => [scanner.value, scanner])
);
export const STATIC_PROJECT_SCANNER_VALUES = PROJECT_AVAILABLE_SCANNERS.map(
  (scanner) => scanner.value
).filter(
  (value) => !DAST_SCANNER_VALUES.includes(value) && !HOST_AUDIT_SCANNER_VALUES.includes(value)
);

export function scannerAllowedForMode(scanner, scanMode = "repository") {
  const value = String(scanner || "")
    .trim()
    .toLowerCase();
  if (scanMode === "live") return DAST_SCANNER_VALUES.includes(value);
  if (scanMode === "repository") return STATIC_PROJECT_SCANNER_VALUES.includes(value);
  return PROJECT_AVAILABLE_SCANNERS.some((option) => option.value === value);
}

export function scannersForMode(scanMode = "repository") {
  return PROJECT_AVAILABLE_SCANNERS.filter((option) =>
    scannerAllowedForMode(option.value, scanMode)
  );
}

export function defaultScannersForMode(scanMode = "repository") {
  if (scanMode === "live") return [...PROJECT_DEFAULT_DAST_SCANNERS];
  if (scanMode === "full_assessment") {
    return [...PROJECT_DEFAULT_SCANNERS, ...PROJECT_DEFAULT_DAST_SCANNERS];
  }
  return [...PROJECT_DEFAULT_SCANNERS];
}

export const SCHEDULE_SCAN_TYPE_OPTIONS = [
  { value: "sast", label: "SAST", desc: "Static analysis" },
  { value: "sca", label: "SCA", desc: "Dependency check" },
  { value: "secrets", label: "Secrets", desc: "Secret detection" },
  { value: "comprehensive", label: "Comprehensive", desc: "All repository scanners" },
];

export const SCHEDULE_DEFAULT_SCAN_TYPES = ["sast", "sca", "secrets"];

const PROJECT_AVAILABLE_VALUES = PROJECT_AVAILABLE_SCANNERS.map((option) => option.value);
const PROJECT_ALIASES = {
  sast: ["bandit", "ai-app"],
  code_quality: ["bandit", "ai-app"],
  ai_app: "ai-app",
  secrets: "detect-secrets",
  secret: "detect-secrets",
  dependency: "safety",
  dependencies: "safety",
  sca: "safety",
  comprehensive: PROJECT_DEFAULT_SCANNERS,
};
for (const option of PROJECT_AVAILABLE_SCANNERS) {
  PROJECT_ALIASES[option.value] = option.value;
}

const SCHEDULE_SUPPORTED = SCHEDULE_SCAN_TYPE_OPTIONS.map((option) => option.value);
const SCHEDULE_ALIASES = {
  sast: "sast",
  code_quality: "sast",
  ai_app: "sast",
  secrets: "secrets",
  secret: "secrets",
  dependency: "sca",
  dependencies: "sca",
  sca: "sca",
  comprehensive: "comprehensive",
};

export const normalizeProjectScanners = (values) => {
  const selected = new Set();
  (values || []).forEach((raw) => {
    const canonical = PROJECT_ALIASES[String(raw).trim().toLowerCase()];
    if (!canonical) return;
    const list = Array.isArray(canonical) ? canonical : [canonical];
    list.forEach((item) => {
      if (PROJECT_AVAILABLE_VALUES.includes(item)) selected.add(item);
    });
  });
  const ordered = PROJECT_AVAILABLE_VALUES.filter((value) => selected.has(value));
  return ordered.length > 0 ? ordered : [...PROJECT_DEFAULT_SCANNERS];
};

export const normalizeProjectScannersForMode = (values, scanMode = "repository") => {
  const selected = new Set();
  (values || []).forEach((raw) => {
    const canonical = PROJECT_ALIASES[String(raw).trim().toLowerCase()];
    if (!canonical) return;
    const list = Array.isArray(canonical) ? canonical : [canonical];
    list.forEach((item) => {
      if (PROJECT_AVAILABLE_VALUES.includes(item) && scannerAllowedForMode(item, scanMode)) {
        selected.add(item);
      }
    });
  });
  const ordered = PROJECT_AVAILABLE_VALUES.filter(
    (value) => selected.has(value) && scannerAllowedForMode(value, scanMode)
  );
  return ordered.length > 0 ? ordered : defaultScannersForMode(scanMode);
};

export const normalizeScheduleScanTypes = (values) => {
  const selected = new Set();
  (values || []).forEach((raw) => {
    const canonical = SCHEDULE_ALIASES[String(raw).trim().toLowerCase()];
    if (canonical && SCHEDULE_SUPPORTED.includes(canonical)) selected.add(canonical);
  });
  const ordered = SCHEDULE_SUPPORTED.filter((value) => selected.has(value));
  return ordered.length > 0 ? ordered : [...SCHEDULE_DEFAULT_SCAN_TYPES];
};
