export const PROJECT_SCANNER_OPTIONS = [
  { value: "sast", label: "SAST", description: "Static code analysis" },
  { value: "secrets", label: "Secrets", description: "Credential detection" },
  { value: "dependency", label: "Dependencies", description: "Vulnerable packages" },
];

export const SCHEDULE_SCAN_TYPE_OPTIONS = [
  { value: "sast", label: "SAST", desc: "Static analysis" },
  { value: "sca", label: "SCA", desc: "Dependency check" },
  { value: "secrets", label: "Secrets", desc: "Secret detection" },
  { value: "comprehensive", label: "Comprehensive", desc: "All repository scanners" },
];

export const PROJECT_DEFAULT_SCANNERS = ["sast", "secrets", "dependency"];
export const SCHEDULE_DEFAULT_SCAN_TYPES = ["sast", "sca", "secrets"];

const PROJECT_SUPPORTED = PROJECT_SCANNER_OPTIONS.map((option) => option.value);
const SCHEDULE_SUPPORTED = SCHEDULE_SCAN_TYPE_OPTIONS.map((option) => option.value);

const PROJECT_ALIASES = {
  sast: "sast",
  code_quality: "sast",
  ai_app: "sast",
  secrets: "secrets",
  secret: "secrets",
  dependency: "dependency",
  dependencies: "dependency",
  sca: "dependency",
  comprehensive: "comprehensive",
};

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

const normalize = (values, aliases, supported, defaults, expandComprehensive) => {
  const selected = new Set();

  (values || []).forEach((raw) => {
    const canonical = aliases[String(raw).trim().toLowerCase()];
    if (!canonical) return;
    if (canonical === "comprehensive" && expandComprehensive) {
      supported.forEach((value) => selected.add(value));
    } else if (supported.includes(canonical)) {
      selected.add(canonical);
    }
  });

  const ordered = supported.filter((value) => selected.has(value));
  return ordered.length > 0 ? ordered : [...defaults];
};

export const normalizeProjectScanners = (values) =>
  normalize(values, PROJECT_ALIASES, PROJECT_SUPPORTED, PROJECT_DEFAULT_SCANNERS, true);

export const normalizeScheduleScanTypes = (values) =>
  normalize(values, SCHEDULE_ALIASES, SCHEDULE_SUPPORTED, SCHEDULE_DEFAULT_SCAN_TYPES);
