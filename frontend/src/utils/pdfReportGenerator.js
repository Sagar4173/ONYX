import { generatePDF } from "./pdfGenerator";

/**
 * Report PDF theme.
 *
 * The report uses the same Obsidian & Brass language as the product: a dark
 * obsidian cover, warm bone interior pages, brass rules, serif display type,
 * and monospace metadata labels. Interior pages stay light so the document is
 * legible when printed, while the cover carries the dark brand statement.
 */
const THEME = {
  ink: "#0b0c0d",
  panel: "#0e1011",
  well: "#111314",
  borderDark: "#232426",
  paper: "#f4f1ea",
  paperAlt: "#ece7db",
  paperDeep: "#e2dccf",
  paperCard: "#f8f5ee",
  border: "#d8d2c6",
  bone: "#e9e7e1",
  white: "#f4f1ea",
  text: "#1b1c1e",
  muted: "#6d6a61",
  faint: "#8b877c",
  dim: "#55534c",
  brass: "#d3a747",
  brassDeep: "#8a6423",
};

const DISPLAY_FONT = "Georgia, 'Times New Roman', serif";
const MONO_FONT = "'Courier New', Consolas, monospace";
const SANS_FONT = "'Segoe UI', Arial, sans-serif";

const SEVERITY = {
  critical: {
    label: "Critical",
    color: "#9c3d34",
    dark: "#d98a80",
    bg: "#f3e5e1",
    border: "#d9b4ad",
  },
  high: {
    label: "High",
    color: "#9a5a29",
    dark: "#d9a06b",
    bg: "#f5e9dc",
    border: "#dfc3a7",
  },
  medium: {
    label: "Medium",
    color: "#7d631f",
    dark: "#d6bd70",
    bg: "#f3eed9",
    border: "#d9cd9e",
  },
  low: {
    label: "Low",
    color: "#476b4d",
    dark: "#92b38c",
    bg: "#e7eee4",
    border: "#bfcdb9",
  },
  info: {
    label: "Info",
    color: "#5f5c54",
    dark: "#b1ada2",
    bg: "#ece9e2",
    border: "#cec9be",
  },
};

const SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"];

export const COMPLIANCE_STANDARDS = {
  OWASP: {
    name: "OWASP Top 10",
    version: "2021",
    short: "OWASP",
    description: "Open Web Application Security Project Top 10 Security Risks",
    categories: {
      A01: "Broken Access Control",
      A02: "Cryptographic Failures",
      A03: "Injection",
      A04: "Insecure Design",
      A05: "Security Misconfiguration",
      A06: "Vulnerable and Outdated Components",
      A07: "Identification and Authentication Failures",
      A08: "Software and Data Integrity Failures",
      A09: "Security Logging and Monitoring Failures",
      A10: "Server-Side Request Forgery (SSRF)",
    },
  },
  NIST: {
    name: "NIST Cybersecurity Framework",
    version: "1.1",
    short: "NIST",
    description: "National Institute of Standards and Technology Cybersecurity Framework",
    categories: {
      ID: "Identify",
      PR: "Protect",
      DE: "Detect",
      RS: "Respond",
      RC: "Recover",
    },
  },
  ISO27001: {
    name: "ISO/IEC 27001",
    version: "2013",
    short: "ISO",
    description: "Information Security Management Systems Requirements",
    categories: {
      "A.8": "Asset Management",
      "A.9": "Access Control",
      "A.10": "Cryptography",
      "A.11": "Physical and Environmental Security",
      "A.12": "Operations Security",
      "A.13": "Communications Security",
      "A.14": "System Acquisition, Development and Maintenance",
      "A.15": "Supplier Relationships",
      "A.16": "Information Security Incident Management",
      "A.17": "Information Security Aspects of Business Continuity Management",
      "A.18": "Compliance",
    },
  },
  PCI_DSS: {
    name: "PCI DSS",
    version: "4.0",
    short: "PCI",
    description: "Payment Card Industry Data Security Standard",
    categories: {
      1: "Install and maintain network security controls",
      2: "Apply secure configurations to all system components",
      3: "Protect stored account data",
      4: "Protect cardholder data with strong cryptography",
      5: "Protect all systems against malware",
      6: "Develop and maintain secure systems and software",
      7: "Restrict access to system components and cardholder data",
      8: "Identify users and authenticate access",
      9: "Restrict physical access to cardholder data",
      10: "Log and monitor all access to system components",
      11: "Test security of systems and networks regularly",
      12: "Support information security with organizational policies",
    },
  },
};

const escapeHtml = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (character) =>
      ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      })[character]
  );

const asText = (value, fallback = "Not provided") => {
  if (value === null || value === undefined || value === "") return fallback;
  if (Array.isArray(value)) {
    const joined = value
      .map((entry) => asText(entry, ""))
      .filter((entry) => entry.trim().length > 0)
      .join(", ");
    return joined || fallback;
  }
  if (typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return fallback;
    }
  }
  return String(value);
};

const safe = (value, fallback = "Not provided") => escapeHtml(asText(value, fallback));

/**
 * Inline ONYX ring for report pages.
 *
 * PDF pages are rendered by html2canvas, so the mark is emitted as a
 * self-contained SVG with fixed brand colors rather than relying on currentColor.
 */
const onyxMark = (size = 34, ringColor = THEME.bone) => {
  // Mirrors OnyxLogo: below 24px the split facet reads as noise, so the mark
  // falls back to the single-cut "mini" facet used by the favicon.
  const facet =
    size < 24
      ? `<path d="M49 15 L56 32 L49.5 32 A17.5 17.5 0 0 0 44.37 19.63 Z" fill="${THEME.brass}"/>`
      : `<path d="M49 15 L52.5 23.5 L46.9 25.8 A17.5 17.5 0 0 0 44.37 19.63 Z" fill="#e0c06d"/>
    <path d="M52.5 23.5 L56 32 L49.5 32 A17.5 17.5 0 0 0 46.9 25.8 Z" fill="#a37128"/>
    <path d="M52.5 23.5 L46.9 25.8" stroke="#8a6423" stroke-width="0.55" opacity="0.8"/>`;

  return `
  <svg width="${size}" height="${size}" viewBox="8 8 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" style="display:block;">
    <path d="M32 8 L49 15 L56 32 L49 49 L32 56 L15 49 L8 32 L15 15 Z M32 14.5 A17.5 17.5 0 1 0 32 49.5 A17.5 17.5 0 1 0 32 14.5 Z" fill="${ringColor}" fill-rule="evenodd"/>
    ${facet}
    <path d="M49 15 L56 32" stroke="#e0c06d" stroke-width="0.8"/>
  </svg>
`;
};

const safeLines = (value, fallback = "") =>
  escapeHtml(asText(value, fallback)).replace(/\r?\n/g, "<br/>");

const safeCode = (value) => {
  const raw = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  return escapeHtml(raw ?? "");
};

const formatDate = (value, withTime = false) => {
  if (!value) return "Not recorded";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return asText(value);
  return date.toLocaleString("en-US", {
    year: "numeric",
    month: "long",
    day: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
};

const clamp = (value, minimum = 0, maximum = 100) =>
  Math.min(maximum, Math.max(minimum, Number.isFinite(value) ? value : minimum));

const normalizeSeverity = (finding) => {
  let severity = finding?.severity;
  if (severity && typeof severity === "object") severity = severity.value;
  const key = String(severity || "info").toLowerCase();
  return SEVERITY[key] ? key : "info";
};

const getDefaultRemediation = (finding) => {
  const title = String(finding?.title || finding?.message || "").toLowerCase();
  const description = String(finding?.description || "").toLowerCase();

  if (title.includes("sql") || description.includes("sql injection")) {
    return "Use parameterized queries or prepared statements instead of string concatenation. Validate input and use the project's ORM or query builder.";
  }
  if (title.includes("xss") || description.includes("cross-site scripting")) {
    return "Encode user-supplied data before rendering it. Add a Content Security Policy and sanitize any HTML input.";
  }
  if (
    title.includes("hardcoded") ||
    description.includes("secret") ||
    description.includes("password")
  ) {
    return "Remove hardcoded credentials. Move secrets into environment variables or a managed secret store, then rotate the exposed value.";
  }
  if (title.includes("auth") || description.includes("authentication")) {
    return "Use a vetted authentication mechanism with secure session management, short-lived tokens, and multi-factor authentication where possible.";
  }
  if (title.includes("crypto") || description.includes("encryption")) {
    return "Use modern algorithms and key sizes such as AES-256 and RSA-2048 or stronger. Remove deprecated hashes and ciphers.";
  }
  if (title.includes("injection") || description.includes("command injection")) {
    return "Validate and sanitize untrusted input. Avoid passing user data to shell commands, and use safe APIs with explicit argument lists.";
  }
  if (title.includes("path") || description.includes("traversal")) {
    return "Normalize and validate file paths against an allowlisted directory. Never pass user input directly into filesystem operations.";
  }
  if (title.includes("ssrf") || description.includes("server-side request")) {
    return "Validate outbound URLs against an allowlist of hosts and schemes. Block private address ranges and unnecessary redirects.";
  }
  if (title.includes("insecure") || description.includes("http://")) {
    return "Use HTTPS for all transport. Enable HSTS and ensure internal service calls are encrypted as well.";
  }
  if (title.includes("log") || description.includes("sensitive data")) {
    return "Remove sensitive values from logs. Apply masking at the logging boundary and restrict access to retained logs.";
  }
  return "Review the affected code and apply the relevant secure coding guidance. Consult OWASP guidance for this vulnerability class and add a regression test.";
};

export const getAllFindings = (report) => {
  if (report?.findings && Array.isArray(report.findings)) {
    return [...report.findings];
  }

  if (!Array.isArray(report?.scan_results)) return [];

  return report.scan_results.flatMap((scanResult) =>
    Array.isArray(scanResult?.findings) ? scanResult.findings : []
  );
};

const PDF_CSS = `
  .pdf-doc {
    width: 794px;
    margin: 0;
    padding: 0;
    background: ${THEME.paper};
    color: ${THEME.text};
    font-family: ${SANS_FONT};
    font-size: 12px;
    line-height: 1.6;
    -webkit-font-smoothing: antialiased;
  }
  .pdf-doc * { box-sizing: border-box; }
  .pdf-page {
    width: 794px;
    height: 1122px;
    position: relative;
    overflow: hidden;
    background: ${THEME.paper};
  }
  .pdf-section {
    width: 794px;
    padding: 54px 56px 60px;
    background: ${THEME.paper};
  }
  .pdf-cover {
    height: 1122px;
    padding: 54px 56px 42px;
    background: ${THEME.ink};
    color: ${THEME.bone};
    position: relative;
  }
  .pdf-toc {
    padding: 54px 56px 48px;
  }
  .pdf-footer {
    min-height: 1122px;
    padding: 54px 56px 48px;
    background: ${THEME.ink};
    color: ${THEME.bone};
  }
  .mono {
    font-family: ${MONO_FONT};
    font-size: 9px;
    letter-spacing: 1.4px;
    text-transform: uppercase;
  }
  .display { font-family: ${DISPLAY_FONT}; font-weight: normal; }
  .muted { color: ${THEME.muted}; }
  .faint { color: ${THEME.faint}; }
  .brass { color: ${THEME.brassDeep}; }
  .pdf-cover .brass, .pdf-footer .brass { color: ${THEME.brass}; }
  .rule {
    height: 1px;
    background: ${THEME.brass};
    opacity: 0.55;
    margin: 18px 0 24px;
  }
  .cover-rule {
    height: 2px;
    background: ${THEME.brass};
    margin: 0 0 28px;
  }
  .cover-title {
    font-family: ${DISPLAY_FONT};
    font-size: 44px;
    line-height: 1.04;
    letter-spacing: -0.5px;
    color: ${THEME.white};
    margin: 12px 0 0;
    font-weight: normal;
  }
  .cover-subtitle {
    font-size: 13px;
    line-height: 1.7;
    color: ${THEME.faint};
    margin: 20px 0 0;
    max-width: 500px;
  }
  .cover-project {
    font-family: ${DISPLAY_FONT};
    font-size: 18px;
    color: ${THEME.bone};
    margin: 10px 0 0;
  }
  .cover-stats {
    width: 100%;
    border-collapse: collapse;
    margin-top: 34px;
  }
  .cover-stats td {
    width: 25%;
    padding: 16px 14px;
    border: 1px solid ${THEME.borderDark};
    background: ${THEME.panel};
    vertical-align: top;
  }
  .cover-stats .value {
    font-family: ${DISPLAY_FONT};
    font-size: 28px;
    line-height: 1.1;
    color: ${THEME.white};
  }
  .cover-stats .label {
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: ${THEME.faint};
    margin-top: 6px;
  }
  .cover-meta {
    width: 100%;
    border-collapse: collapse;
    margin-top: 36px;
    font-family: ${MONO_FONT};
    font-size: 9px;
    color: ${THEME.faint};
  }
  .cover-meta td {
    padding: 4px 0;
    vertical-align: top;
    line-height: 1.7;
  }
  .cover-meta .value { color: ${THEME.bone}; }
  .cover-foot {
    position: absolute;
    left: 56px;
    right: 56px;
    bottom: 38px;
    border-top: 1px solid ${THEME.borderDark};
    padding-top: 16px;
    font-size: 9px;
    color: ${THEME.faint};
    line-height: 1.6;
  }
  .toc-title {
    font-family: ${DISPLAY_FONT};
    font-size: 34px;
    line-height: 1.1;
    color: ${THEME.text};
    margin: 8px 0 0;
    font-weight: normal;
  }
  .toc-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 30px;
  }
  .toc-table td {
    padding: 15px 0;
    border-bottom: 1px solid ${THEME.border};
    vertical-align: top;
  }
  .toc-index {
    width: 54px;
    font-family: ${MONO_FONT};
    font-size: 10px;
    color: ${THEME.brassDeep};
    letter-spacing: 1px;
  }
  .toc-name {
    font-family: ${DISPLAY_FONT};
    font-size: 17px;
    color: ${THEME.text};
    line-height: 1.3;
  }
  .toc-desc {
    font-size: 11px;
    color: ${THEME.muted};
    margin-top: 3px;
    line-height: 1.5;
  }
  .snapshot {
    width: 100%;
    border-collapse: collapse;
    margin-top: 34px;
    border: 1px solid ${THEME.border};
    background: ${THEME.paperAlt};
  }
  .snapshot td {
    width: 25%;
    padding: 14px 14px;
    vertical-align: top;
    border-right: 1px solid ${THEME.border};
  }
  .snapshot td:last-child { border-right: none; }
  .snapshot .value {
    font-size: 12px;
    color: ${THEME.text};
    line-height: 1.45;
    margin-top: 4px;
    word-break: break-word;
  }
  .section-head {
    width: 100%;
    border-collapse: collapse;
  }
  .section-head td { vertical-align: top; }
  .section-index {
    width: 56px;
    padding-right: 18px;
    border-right: 1px solid ${THEME.border};
    font-family: ${MONO_FONT};
    font-size: 11px;
    letter-spacing: 1px;
    color: ${THEME.brassDeep};
  }
  .section-body { padding-left: 20px; }
  .section-title {
    font-family: ${DISPLAY_FONT};
    font-size: 28px;
    line-height: 1.15;
    color: ${THEME.text};
    margin: 3px 0 8px;
    font-weight: normal;
  }
  .section-intro {
    font-size: 12px;
    color: ${THEME.muted};
    line-height: 1.65;
    margin: 0;
    max-width: 610px;
  }
  .metric-grid {
    width: 100%;
    border-collapse: separate;
    border-spacing: 12px 0;
    margin: 0 -12px;
  }
  .metric-card {
    width: 50%;
    padding: 20px 22px;
    border: 1px solid ${THEME.border};
    background: ${THEME.paperCard};
    vertical-align: top;
  }
  .metric-value {
    font-family: ${DISPLAY_FONT};
    font-size: 48px;
    line-height: 1;
    margin: 8px 0 2px;
  }
  .metric-note {
    font-size: 11px;
    color: ${THEME.muted};
    line-height: 1.55;
    margin-top: 8px;
  }
  .card {
    border: 1px solid ${THEME.border};
    background: ${THEME.paperCard};
    padding: 18px 20px;
  }
  .dark-card {
    border: 1px solid ${THEME.borderDark};
    background: ${THEME.ink};
    color: ${THEME.bone};
    padding: 20px 22px;
  }
  .dark-card .card-title {
    font-family: ${DISPLAY_FONT};
    font-size: 18px;
    color: ${THEME.white};
    margin: 0 0 10px;
    font-weight: normal;
  }
  .dark-card p, .dark-card li { color: ${THEME.bone}; }
  .card-title {
    font-family: ${DISPLAY_FONT};
    font-size: 18px;
    color: ${THEME.text};
    margin: 0 0 10px;
    font-weight: normal;
  }
  .bar-track {
    height: 8px;
    background: ${THEME.paperDeep};
    overflow: hidden;
  }
  .bar-fill {
    display: block;
    height: 8px;
    min-width: 0;
  }
  .data-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 14px;
  }
  .data-table th {
    background: ${THEME.ink};
    color: ${THEME.bone};
    font-family: ${MONO_FONT};
    font-size: 8px;
    font-weight: normal;
    letter-spacing: 1px;
    text-transform: uppercase;
    text-align: left;
    padding: 10px 12px;
  }
  .data-table td {
    padding: 10px 12px;
    border-bottom: 1px solid ${THEME.border};
    font-size: 11px;
    color: ${THEME.text};
    vertical-align: top;
    line-height: 1.55;
  }
  .data-table .label {
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 0.8px;
    text-transform: uppercase;
    color: ${THEME.muted};
    width: 16%;
  }
  .severity-grid {
    width: 100%;
    border-collapse: separate;
    border-spacing: 7px 0;
    margin: 0 -7px;
  }
  .severity-cell {
    width: 20%;
    padding: 14px 10px;
    border: 1px solid ${THEME.border};
    text-align: center;
    vertical-align: top;
  }
  .severity-count {
    font-family: ${DISPLAY_FONT};
    font-size: 30px;
    line-height: 1;
  }
  .severity-label {
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin-top: 5px;
  }
  .severity-note {
    font-size: 9px;
    color: ${THEME.muted};
    margin-top: 2px;
  }
  .finding-group {
    margin-top: 26px;
  }
  .group-head {
    width: 100%;
    border-collapse: collapse;
    border-bottom: 1px solid;
    margin-bottom: 12px;
  }
  .group-head td { padding: 0 0 8px; vertical-align: bottom; }
  .group-title {
    font-family: ${DISPLAY_FONT};
    font-size: 19px;
    line-height: 1.2;
    font-weight: normal;
  }
  .group-count {
    text-align: right;
    font-family: ${MONO_FONT};
    font-size: 9px;
    color: ${THEME.muted};
  }
  .finding {
    border: 1px solid ${THEME.border};
    border-left-width: 4px;
    background: ${THEME.paperCard};
    padding: 17px 18px;
    margin-bottom: 14px;
  }
  .finding-title-row {
    width: 100%;
    border-collapse: collapse;
  }
  .finding-title {
    font-family: ${DISPLAY_FONT};
    font-size: 17px;
    line-height: 1.35;
    color: ${THEME.text};
    margin: 0;
    font-weight: normal;
  }
  .finding-tags {
    text-align: right;
    vertical-align: top;
    white-space: nowrap;
  }
  .tag {
    display: inline-block;
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 0.4px;
    padding: 3px 7px;
    border: 1px solid ${THEME.border};
    background: ${THEME.paper};
    color: ${THEME.muted};
    margin-left: 4px;
  }
  .meta-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 12px;
    background: ${THEME.paper};
    border: 1px solid ${THEME.border};
  }
  .meta-table td {
    padding: 8px 10px;
    vertical-align: top;
    font-size: 10px;
    border-bottom: 1px solid ${THEME.border};
  }
  .meta-table tr:last-child td { border-bottom: none; }
  .meta-table .label {
    width: 18%;
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 0.7px;
    text-transform: uppercase;
    color: ${THEME.muted};
  }
  .meta-table .value {
    color: ${THEME.text};
    word-break: break-word;
    font-family: ${MONO_FONT};
    font-size: 9px;
  }
  .description {
    margin-top: 12px;
    font-size: 12px;
    line-height: 1.7;
    color: ${THEME.text};
  }
  .sub-label {
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: ${THEME.muted};
    margin-bottom: 5px;
  }
  pre.code {
    margin: 0;
    background: ${THEME.ink};
    color: ${THEME.bone};
    border: 1px solid ${THEME.borderDark};
    padding: 12px 14px;
    font-family: ${MONO_FONT};
    font-size: 10px;
    line-height: 1.6;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .fix {
    margin-top: 12px;
    border: 1px solid ${THEME.border};
    border-left: 3px solid ${THEME.brass};
    background: ${THEME.paperAlt};
    padding: 12px 14px;
    font-size: 11px;
    line-height: 1.65;
    color: ${THEME.text};
  }
  .empty-state {
    margin-top: 24px;
    padding: 30px 24px;
    border: 1px solid ${THEME.border};
    background: ${THEME.paperCard};
    text-align: center;
  }
  .standard {
    border: 1px solid ${THEME.border};
    background: ${THEME.paperCard};
    padding: 18px 20px;
    margin-bottom: 16px;
  }
  .standard-head {
    width: 100%;
    border-collapse: collapse;
  }
  .standard-code {
    font-family: ${MONO_FONT};
    font-size: 9px;
    letter-spacing: 1px;
    color: ${THEME.brassDeep};
  }
  .standard-name {
    font-family: ${DISPLAY_FONT};
    font-size: 18px;
    color: ${THEME.text};
    margin: 3px 0 0;
    font-weight: normal;
  }
  .standard-score {
    text-align: right;
    font-family: ${DISPLAY_FONT};
    font-size: 30px;
    line-height: 1;
  }
  .category-grid {
    width: 100%;
    border-collapse: separate;
    border-spacing: 5px;
    margin-top: 12px;
  }
  .category-grid td {
    width: 50%;
    padding: 7px 9px;
    border: 1px solid ${THEME.border};
    background: ${THEME.paper};
    vertical-align: top;
    font-size: 10px;
    line-height: 1.45;
  }
  .category-grid .code {
    font-family: ${MONO_FONT};
    font-size: 8px;
    color: ${THEME.muted};
    margin-right: 5px;
  }
  .category-grid .affected {
    background: ${SEVERITY.critical.bg};
    border-color: ${SEVERITY.critical.border};
  }
  .category-grid .affected .code { color: ${SEVERITY.critical.color}; }
  .priority-group {
    border-top: 1px solid ${THEME.border};
    padding: 16px 0 4px;
  }
  .priority-title {
    font-family: ${DISPLAY_FONT};
    font-size: 17px;
    margin: 0 0 8px;
    font-weight: normal;
  }
  .priority-list {
    margin: 0;
    padding-left: 18px;
    font-size: 12px;
    line-height: 1.8;
  }
  .ai-header {
    border: 1px solid ${THEME.borderDark};
    background: ${THEME.ink};
    color: ${THEME.bone};
    padding: 20px 22px;
  }
  .ai-header-table {
    width: 100%;
    border-collapse: collapse;
  }
  .ai-header-table td { vertical-align: top; }
  .ai-stat {
    width: 112px;
    padding: 10px 12px;
    border: 1px solid ${THEME.borderDark};
    background: ${THEME.panel};
    text-align: center;
  }
  .ai-stat .value {
    font-family: ${DISPLAY_FONT};
    font-size: 24px;
    line-height: 1.1;
  }
  .ai-stat .label {
    font-family: ${MONO_FONT};
    font-size: 8px;
    letter-spacing: 0.8px;
    text-transform: uppercase;
    color: ${THEME.faint};
    margin-top: 4px;
  }
  .grid-2 {
    width: 100%;
    border-collapse: separate;
    border-spacing: 8px;
    margin: 0 -8px;
  }
  .grid-2 td {
    width: 50%;
    padding: 11px 12px;
    border: 1px solid ${THEME.border};
    background: ${THEME.paperCard};
    vertical-align: top;
    font-size: 11px;
    line-height: 1.55;
  }
  .roadmap-step {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 10px;
  }
  .roadmap-step td { vertical-align: top; }
  .roadmap-index {
    width: 30px;
    font-family: ${MONO_FONT};
    font-size: 10px;
    color: ${THEME.brassDeep};
  }
  .roadmap-body {
    border: 1px solid ${THEME.border};
    background: ${THEME.paperCard};
    padding: 10px 12px;
  }
  .doc-note {
    font-size: 11px;
    line-height: 1.75;
    color: ${THEME.bone};
  }
  .doc-note .muted { color: ${THEME.faint}; }
  .final-wordmark {
    font-family: ${DISPLAY_FONT};
    font-size: 30px;
    letter-spacing: 5px;
    color: ${THEME.brass};
  }
  .final-meta {
    width: 100%;
    border-collapse: collapse;
    margin-top: 26px;
  }
  .final-meta td {
    padding: 14px 12px;
    border: 1px solid ${THEME.borderDark};
    background: ${THEME.panel};
    vertical-align: top;
  }
  .final-meta .value {
    font-family: ${MONO_FONT};
    font-size: 9px;
    color: ${THEME.bone};
    margin-top: 5px;
    word-break: break-word;
  }
  .page-break { page-break-after: always; }
`;

const sectionHeader = (index, eyebrow, title, intro = "") => `
  <table class="section-head">
    <tr>
      <td class="section-index">${safe(index, "")}</td>
      <td class="section-body">
        <div class="mono brass">${safe(eyebrow, "")}</div>
        <h2 class="section-title">${safe(title, "")}</h2>
        ${intro ? `<p class="section-intro">${safe(intro, "")}</p>` : ""}
      </td>
    </tr>
  </table>
  <div class="rule"></div>
`;

const severityCountsFor = (report, findings) => {
  const reported = report?.findings_by_severity || {};
  const derived = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };

  findings.forEach((finding) => {
    derived[normalizeSeverity(finding)] += 1;
  });

  return SEVERITY_ORDER.reduce((counts, severity) => {
    counts[severity] = Math.max(Number(reported[severity]) || 0, derived[severity]);
    return counts;
  }, {});
};

const buildCover = ({
  projectName,
  report,
  reportId,
  securityScore,
  securityGrade,
  gradeColorDark,
  riskLevel,
  riskColorDark,
  severity,
  totalFindings,
  generatedAt,
}) => {
  const priorityFindings = severity.critical + severity.high;
  const repo = report?.git_metadata?.repository_url;
  const branch = report?.git_metadata?.branch || "main";

  return `
    <section class="pdf-cover html2pdf__page-break">
      <div class="cover-rule"></div>
      <table style="width:100%; border-collapse:collapse;">
        <tr>
          <td style="vertical-align:top;">
            <div style="font-size:0; line-height:1; white-space:nowrap;">
              <span style="display:inline-block; vertical-align:baseline; margin-right:1px;">${onyxMark(18)}</span><span class="display" style="font-size:26px; letter-spacing:7px; line-height:1; color:${THEME.white};">NYX</span>
            </div>
            <div class="mono" style="color:${THEME.faint}; margin-top:4px;">Security Intelligence Platform</div>
          </td>
          <td style="text-align:right; vertical-align:top;">
            <div class="mono" style="color:${THEME.brass};">Confidential</div>
            <div class="mono" style="color:${THEME.faint}; margin-top:4px;">Security assessment</div>
          </td>
        </tr>
      </table>

      <div style="margin-top:118px;">
        <div class="mono" style="color:${THEME.brass};">Security assessment report</div>
        <h1 class="cover-title">Security<br/>Vulnerability<br/>Assessment</h1>
        <div style="width:76px; height:2px; background:${THEME.brass}; margin:26px 0 0;"></div>
        <p class="cover-subtitle">A complete review of the scanned codebase, with severity-ranked findings, remediation guidance, and compliance context.</p>
        <p class="cover-project">${safe(projectName)}</p>
      </div>

      <table class="cover-stats">
        <tr>
          <td>
            <div class="value" style="color:${gradeColorDark};">${securityScore}</div>
            <div class="label">Security score</div>
          </td>
          <td>
            <div class="value" style="color:${riskColorDark}; font-size:22px; padding-top:6px;">${safe(riskLevel)}</div>
            <div class="label">Risk level</div>
          </td>
          <td>
            <div class="value">${totalFindings}</div>
            <div class="label">Total findings</div>
          </td>
          <td>
            <div class="value" style="color:${priorityFindings > 0 ? SEVERITY.critical.dark : THEME.bone};">${priorityFindings}</div>
            <div class="label">Critical + high</div>
          </td>
        </tr>
      </table>

      <table class="cover-meta">
        <tr>
          <td style="width:50%;">
            <div>Report ID</div>
            <div class="value">${safe(reportId, "Not assigned")}</div>
          </td>
          <td style="width:50%;">
            <div>Generated</div>
            <div class="value">${safe(generatedAt)}</div>
          </td>
        </tr>
        <tr>
          <td>
            <div>Scan ID</div>
            <div class="value">${safe(report?.scan_id, "Not recorded")}</div>
          </td>
          <td>
            <div>Branch</div>
            <div class="value">${safe(branch, "Not recorded")}</div>
          </td>
        </tr>
        ${
          repo
            ? `<tr><td colspan="2"><div>Repository</div><div class="value" style="word-break:break-all;">${safe(repo)}</div></td></tr>`
            : ""
        }
      </table>

      <div class="cover-foot">
        <div class="mono" style="color:${THEME.brass}; margin-bottom:6px;">Grade ${safe(securityGrade, "N/A")}</div>
        <div>This document contains sensitive security information. Restrict distribution to authorized personnel.</div>
      </div>
    </section>
  `;
};

const buildToc = ({ projectName, reportId, totalFindings, securityScore }) => {
  const entries = [
    ["01", "Executive Summary", "Security posture, scan details, and severity distribution"],
    ["02", "Detailed Findings", "Every finding with location, context, and remediation guidance"],
    ["03", "Compliance Assessment", "Coverage across OWASP, NIST, ISO 27001, and PCI DSS"],
    ["04", "Remediation Roadmap", "Prioritized actions and secure engineering practices"],
    ["05", "Security Analysis", "Generated AI context or deterministic scan guidance"],
    ["06", "Report Notes", "Methodology, limitations, and confidentiality"],
  ];

  return `
    <section class="pdf-page pdf-toc html2pdf__page-break">
      <div class="mono brass">ONYX / Report</div>
      <h2 class="toc-title">Contents</h2>
      <p class="section-intro" style="margin-top:10px;">A structured record of the security assessment, prepared for review and remediation planning.</p>
      <table class="toc-table">
        ${entries
          .map(
            ([index, name, description]) => `
          <tr>
            <td class="toc-index">${safe(index, "")}</td>
            <td>
              <div class="toc-name">${safe(name, "")}</div>
              <div class="toc-desc">${safe(description, "")}</div>
            </td>
          </tr>
        `
          )
          .join("")}
      </table>

      <table class="snapshot">
        <tr>
          <td><div class="mono faint">Project</div><div class="value">${safe(projectName)}</div></td>
          <td><div class="mono faint">Report ID</div><div class="value">${safe(reportId, "Not assigned")}</div></td>
          <td><div class="mono faint">Findings</div><div class="value" style="font-family:${DISPLAY_FONT}; font-size:22px;">${totalFindings}</div></td>
          <td><div class="mono faint">Security score</div><div class="value" style="font-family:${DISPLAY_FONT}; font-size:22px; color:${THEME.brassDeep};">${securityScore}/100</div></td>
        </tr>
      </table>
    </section>
  `;
};

const buildSummary = ({
  report,
  projectName,
  reportId,
  securityScore,
  securityGrade,
  gradeColor,
  riskLevel,
  riskColor,
  riskDescription,
  severity,
  totalFindings,
}) => {
  const distribution = SEVERITY_ORDER.map((key) => {
    const count = severity[key];
    const percent = totalFindings > 0 ? (count / totalFindings) * 100 : 0;
    return { key, count, percent };
  });

  const duration =
    report?.duration_seconds === null || report?.duration_seconds === undefined
      ? null
      : Number(report.duration_seconds);
  const scannerCount = Array.isArray(report?.scan_results) ? report.scan_results.length : 0;
  const immediateActions =
    severity.critical > 0 || severity.high > 0
      ? `<div class="card" style="border-left:4px solid ${SEVERITY.critical.color}; background:${SEVERITY.critical.bg};">
          <div class="mono" style="color:${SEVERITY.critical.color};">Immediate attention</div>
          <p style="margin:8px 0 0; font-size:12px; line-height:1.7;">
            ${severity.critical > 0 ? `<strong style="color:${SEVERITY.critical.color};">${severity.critical} critical</strong> ${severity.critical === 1 ? "finding" : "findings"} should be fixed within 24 hours.` : ""}
            ${severity.critical > 0 && severity.high > 0 ? " " : ""}
            ${severity.high > 0 ? `<strong style="color:${SEVERITY.high.color};">${severity.high} high</strong> ${severity.high === 1 ? "finding" : "findings"} should be scheduled for the current sprint.` : ""}
          </p>
        </div>`
      : `<div class="card" style="border-left:4px solid ${SEVERITY.low.color}; background:${SEVERITY.low.bg};">
          <div class="mono" style="color:${SEVERITY.low.color};">No urgent findings</div>
          <p style="margin:8px 0 0; font-size:12px; line-height:1.7;">No critical or high-severity findings were reported. Continue routine scanning and maintenance.</p>
        </div>`;

  return `
    <section class="pdf-section html2pdf__page-break">
      ${sectionHeader(
        "01",
        "Overview",
        "Executive Summary",
        "The scan result at a glance, including the composite score, risk posture, and distribution of reported findings."
      )}

      <table class="metric-grid">
        <tr>
          <td class="metric-card">
            <div class="mono faint">Security score</div>
            <div class="metric-value" style="color:${gradeColor};">${securityScore}</div>
            <div class="mono" style="color:${gradeColor};">Grade ${safe(securityGrade, "N/A")}</div>
            <div class="metric-note">Composite score derived from finding severity and any available AI assessment.</div>
          </td>
          <td class="metric-card">
            <div class="mono faint">Risk level</div>
            <div class="metric-value" style="color:${riskColor}; font-size:34px; padding-top:12px;">${safe(riskLevel)}</div>
            <div class="metric-note">${safe(riskDescription)}</div>
          </td>
        </tr>
      </table>

      <div class="card" style="margin-top:18px;">
        <div class="mono faint" style="margin-bottom:14px;">Finding distribution</div>
        ${distribution
          .map(({ key, count, percent }) => {
            const tone = SEVERITY[key];
            return `
              <table style="width:100%; border-collapse:collapse; margin-bottom:9px;">
                <tr>
                  <td style="width:82px; font-family:${MONO_FONT}; font-size:9px; letter-spacing:0.7px; text-transform:uppercase; color:${tone.color};">${tone.label}</td>
                  <td style="padding:0 12px;">
                    <div class="bar-track">
                      <span class="bar-fill" style="width:${Math.max(percent, count > 0 ? 2 : 0)}%; background:${tone.color};"></span>
                    </div>
                  </td>
                  <td style="width:72px; text-align:right; font-family:${MONO_FONT}; font-size:10px; color:${tone.color};">${count} / ${Math.round(percent)}%</td>
                </tr>
              </table>
            `;
          })
          .join("")}
      </div>

      <div class="dark-card" style="margin-top:18px;">
        <div class="mono brass">Assessment overview</div>
        <p style="margin:10px 0 0; font-size:12px; line-height:1.75;">
          This assessment reviewed <strong style="color:${THEME.white};">${safe(projectName)}</strong> and recorded
          <strong style="color:${THEME.white};">${totalFindings}</strong> ${totalFindings === 1 ? "finding" : "findings"}.
          ${severity.critical > 0 ? `<strong style="color:${SEVERITY.critical.dark};"> ${severity.critical} critical</strong> and` : ""}
          ${severity.high > 0 ? `<strong style="color:${SEVERITY.high.dark};"> ${severity.high} high-severity</strong> findings` : " no high-severity findings"}
          are present in the current result. The composite security score is
          <strong style="color:${THEME.brass};">${securityScore}/100</strong> and the assessed risk level is
          <strong style="color:${riskColor};">${safe(riskLevel)}</strong>.
        </p>
      </div>

      <table class="severity-grid" style="margin-top:18px;">
        <tr>
          ${SEVERITY_ORDER.map((key) => {
            const tone = SEVERITY[key];
            return `
              <td class="severity-cell" style="background:${tone.bg}; border-color:${tone.border};">
                <div class="severity-count" style="color:${tone.color};">${severity[key]}</div>
                <div class="severity-label" style="color:${tone.color};">${tone.label}</div>
                <div class="severity-note">${key === "critical" ? "Fix now" : key === "high" ? "This sprint" : key === "medium" ? "Plan fix" : key === "low" ? "Monitor" : "Review"}</div>
              </td>
            `;
          }).join("")}
        </tr>
      </table>

      <div class="mono faint" style="margin-top:24px;">Scan details</div>
      <table class="data-table">
        <tr><td class="label">Project</td><td>${safe(projectName)}</td><td class="label">Report ID</td><td>${safe(reportId, "Not assigned")}</td></tr>
        <tr><td class="label">Scan ID</td><td>${safe(report?.scan_id, "Not recorded")}</td><td class="label">Status</td><td>${safe(report?.status, "Not recorded").toUpperCase()}</td></tr>
        <tr><td class="label">Created</td><td>${safe(formatDate(report?.created_at, true))}</td><td class="label">Completed</td><td>${safe(formatDate(report?.completed_at, true))}</td></tr>
        <tr><td class="label">Duration</td><td>${Number.isFinite(duration) ? `${Math.round(duration)} seconds` : "Not recorded"}</td><td class="label">Scanners</td><td>${scannerCount || "Not recorded"}</td></tr>
        <tr><td class="label">Repository</td><td colspan="3" style="word-break:break-all;">${safe(report?.git_metadata?.repository_url, "Not recorded")}</td></tr>
        <tr><td class="label">Branch</td><td>${safe(report?.git_metadata?.branch, "Not recorded")}</td><td class="label">Commit</td><td style="word-break:break-all;">${safe(report?.git_metadata?.commit_hash, "Not recorded")}</td></tr>
      </table>

      <div style="margin-top:20px;">${immediateActions}</div>
    </section>
  `;
};

const buildFindings = ({ findings, totalFindings }) => {
  const ordered = SEVERITY_ORDER.map((key) => ({
    key,
    findings: findings.filter((finding) => normalizeSeverity(finding) === key),
  })).filter((group) => group.findings.length > 0);

  let body = "";

  if (ordered.length === 0) {
    body = `
      <div class="empty-state">
        <div class="mono brass">Scan result</div>
        <h3 class="card-title" style="margin-top:8px;">${totalFindings === 0 ? "No findings were reported" : "Detailed findings were not included"}</h3>
        <p class="muted" style="margin:0 auto; max-width:480px; font-size:12px; line-height:1.7;">
          ${
            totalFindings === 0
              ? "The scan completed without reporting any vulnerabilities. Continue regular scanning and keep dependencies current."
              : "Severity totals are available in the executive summary, but this report payload does not contain individual finding records."
          }
        </p>
      </div>
    `;
  } else {
    body = ordered
      .map(({ key, findings: groupFindings }) => {
        const tone = SEVERITY[key];
        return `
          <div class="finding-group">
            <table class="group-head" style="border-color:${tone.color};">
              <tr>
                <td class="group-title" style="color:${tone.color};">${tone.label}</td>
                <td class="group-count">${groupFindings.length} ${groupFindings.length === 1 ? "finding" : "findings"}</td>
              </tr>
            </table>
            ${groupFindings
              .map((finding, index) => {
                const title = safe(
                  finding?.title || finding?.message || finding?.rule_id,
                  `Finding ${index + 1}`
                );
                const filePath = safe(finding?.file_path || finding?.path || finding?.location?.path, "Not specified");
                const lineNumber = finding?.line_number || finding?.line || finding?.location?.line;
                const endLine = finding?.end_line || finding?.location?.end_line;
                const column = finding?.column || finding?.col || finding?.location?.column;
                const scanner = safe(finding?.scanner || finding?.tool || finding?.source, "Not recorded");
                const ruleId = finding?.rule_id || finding?.check_id || finding?.id;
                const cwe = finding?.cwe || finding?.cwe_id;
                const owasp = finding?.owasp || finding?.owasp_category;
                const description = finding?.description || finding?.message;
                const recommendation =
                  finding?.recommendation ||
                  finding?.fix ||
                  finding?.remediation ||
                  getDefaultRemediation(finding);
                const codeSnippet =
                  finding?.code_snippet ||
                  finding?.snippet ||
                  finding?.vulnerable_code ||
                  finding?.extra?.lines;
                const category = finding?.category || finding?.vulnerability_class;
                const confidence = finding?.confidence || finding?.certainty;

                const lineLabel = lineNumber
                  ? `${lineNumber}${endLine && endLine !== lineNumber ? `-${endLine}` : ""}${column ? `, col ${column}` : ""}`
                  : "Not recorded";

                const tags = [
                  ruleId ? `<span class="tag">${safe(ruleId, "")}</span>` : "",
                  cwe ? `<span class="tag">${safe(String(cwe).startsWith("CWE") ? cwe : `CWE-${cwe}`, "")}</span>` : "",
                  owasp ? `<span class="tag">${safe(owasp, "")}</span>` : "",
                ]
                  .filter(Boolean)
                  .join("");

                return `
                  <div class="finding" style="border-left-color:${tone.color};">
                    <table class="finding-title-row">
                      <tr>
                        <td><h3 class="finding-title">${title}</h3></td>
                        <td class="finding-tags">${tags}</td>
                      </tr>
                    </table>

                    <table class="meta-table">
                      <tr><td class="label">File</td><td class="value">${filePath}</td><td class="label">Line</td><td class="value">${safe(lineLabel)}</td></tr>
                      <tr><td class="label">Scanner</td><td class="value">${scanner}</td><td class="label">Severity</td><td class="value" style="color:${tone.color};">${tone.label}</td></tr>
                      ${category || confidence ? `<tr><td class="label">Category</td><td class="value">${safe(category, "Not recorded")}</td><td class="label">Confidence</td><td class="value">${safe(confidence, "Not recorded")}</td></tr>` : ""}
                    </table>

                    ${description ? `<div class="description">${safeLines(description, "")}</div>` : ""}
                    ${codeSnippet ? `<div style="margin-top:12px;"><div class="sub-label">Vulnerable code</div><pre class="code">${safeCode(codeSnippet)}</pre></div>` : ""}
                    <div class="fix">
                      <div class="sub-label" style="color:${THEME.brassDeep};">Recommended fix</div>
                      ${safeLines(recommendation, "Review the finding and apply the relevant secure coding guidance.")}
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>
        `;
      })
      .join("");
  }

  return `
    <section class="pdf-section html2pdf__page-break">
      ${sectionHeader(
        "02",
        "Findings",
        "Detailed Vulnerability Analysis",
        "Individual findings are grouped by severity with source location, scanner metadata, and a recommended remediation direction."
      )}
      ${body}
    </section>
  `;
};

const buildCompliance = ({ findings }) => {
  const standards = Object.entries(COMPLIANCE_STANDARDS).map(([key, standard]) => {
    const categories = Object.entries(standard.categories);
    const affected = categories.filter(([code, name]) => {
      const needle = `${code} ${name}`.toLowerCase();
      const shortNeedle = name.toLowerCase().split(" ")[0];
      return findings.some((finding) => {
        const haystack = `${finding?.description || ""} ${finding?.title || ""} ${finding?.message || ""}`.toLowerCase();
        return haystack.includes(code.toLowerCase()) || haystack.includes(shortNeedle) || haystack.includes(needle);
      });
    });
    const affectedCodes = new Set(affected.map(([code]) => code));
    const score = categories.length
      ? Math.round(((categories.length - affected.length) / categories.length) * 100)
      : 100;
    const tone = score >= 80 ? SEVERITY.low : score >= 50 ? SEVERITY.medium : SEVERITY.critical;

    const cells = categories.map(([code, name]) => {
      const isAffected = affectedCodes.has(code);
      return `
        <td class="${isAffected ? "affected" : ""}">
          <span class="code">${safe(code, "")}</span>${safe(name, "")}
        </td>
      `;
    });

    const rows = [];
    for (let index = 0; index < cells.length; index += 2) {
      rows.push(`<tr>${cells[index]}${cells[index + 1] || "<td></td>"}</tr>`);
    }

    return `
      <div class="standard">
        <table class="standard-head">
          <tr>
            <td>
              <div class="standard-code">${safe(standard.short || key, "")} / ${safe(standard.version, "")}</div>
              <h3 class="standard-name">${safe(standard.name, "")}</h3>
            </td>
            <td class="standard-score" style="color:${tone.color};">${score}%</td>
          </tr>
        </table>

        <div class="bar-track" style="margin-top:12px;">
          <span class="bar-fill" style="width:${score}%; background:${tone.color};"></span>
        </div>
        <div class="mono" style="margin-top:7px; font-size:8px; color:${THEME.muted};">
          ${categories.length - affected.length} unaffected / ${affected.length} affected / ${categories.length} categories
        </div>
        <p class="muted" style="font-size:11px; line-height:1.6; margin:8px 0 0;">${safe(standard.description, "")}</p>

        <table class="category-grid">${rows.join("")}</table>
      </div>
    `;
  });

  return `
    <section class="pdf-section html2pdf__page-break">
      ${sectionHeader(
        "03",
        "Compliance",
        "Compliance Assessment",
        "An indicative mapping of reported findings to common control frameworks. This is a coverage view, not a certification."
      )}
      ${standards.join("")}
    </section>
  `;
};

const buildRemediation = ({ severity, findingsBySeverity }) => {
  const groups = [
    {
      key: "critical",
      title: "Immediate",
      timeframe: "Within 24 hours",
      items: findingsBySeverity.critical,
    },
    {
      key: "high",
      title: "High priority",
      timeframe: "Within 7 days",
      items: findingsBySeverity.high,
    },
    {
      key: "medium",
      title: "Medium priority",
      timeframe: "Within 30 days",
      items: findingsBySeverity.medium,
    },
  ].filter((group) => group.items.length > 0 || severity[group.key] > 0);

  const renderedGroups = groups
    .map((group) => {
      const tone = SEVERITY[group.key];
      const titles = group.items
        .slice(0, 6)
        .map((finding) => safe(finding?.title || finding?.message || finding?.rule_id, "Reported finding"));
      if (titles.length === 0 && severity[group.key] > 0) {
        titles.push(`${severity[group.key]} findings reported in this severity band`);
      }

      return `
        <div class="priority-group">
          <div class="mono" style="color:${tone.color};">${safe(group.title, "")} / ${safe(group.timeframe, "")}</div>
          <h3 class="priority-title" style="color:${tone.color};">${severity[group.key]} ${severity[group.key] === 1 ? "finding" : "findings"}</h3>
          <ul class="priority-list">
            ${titles.map((title) => `<li>${title}</li>`).join("")}
          </ul>
        </div>
      `;
    })
    .join("");

  return `
    <section class="pdf-section html2pdf__page-break">
      ${sectionHeader(
        "04",
        "Remediation",
        "Remediation Roadmap",
        "A practical sequence for reducing exposure, followed by durable engineering practices that prevent recurrence."
      )}

      ${renderedGroups || `<div class="empty-state"><p class="muted" style="margin:0;">No remediation items were reported.</p></div>`}

      <div class="dark-card" style="margin-top:22px;">
        <div class="mono brass">General security practices</div>
        <ul style="margin:10px 0 0; padding-left:18px; font-size:12px; line-height:1.9;">
          <li>Keep dependencies current and remove packages that are no longer maintained.</li>
          <li>Use parameterized queries and context-aware output encoding by default.</li>
          <li>Store secrets in a managed secret store; never commit credentials to source control.</li>
          <li>Add security checks to CI and require a clean result before merging to protected branches.</li>
          <li>Validate untrusted input at the boundary and enforce least privilege for service identities.</li>
          <li>Re-scan after remediation and keep the evidence with the release record.</li>
        </ul>
      </div>

      <div class="card" style="margin-top:16px;">
        <div class="mono faint">Verification</div>
        <p style="margin:8px 0 0; font-size:12px; line-height:1.7;">
          After fixes are merged, run the same scanner set against the updated revision. Confirm that the affected rule
          no longer appears, then review the surrounding code path for equivalent variants before closing the finding.
        </p>
      </div>
    </section>
  `;
};

const buildAiAnalysis = ({
  aiAnalysis,
  severity,
  securityScore,
  riskLevel,
  riskColorDark,
}) => {
  const available = aiAnalysis && aiAnalysis.has_analysis !== false;

  if (!available) {
    return `
      <section class="pdf-section html2pdf__page-break">
        ${sectionHeader(
          "05",
          "Intelligence",
          "AI-Powered Security Analysis",
          "No generated analysis was available for this report, so the section falls back to deterministic scan signals."
        )}
        <div class="dark-card">
          <div class="mono brass">Automated assessment</div>
          <h3 class="card-title" style="color:${THEME.white};">AI analysis was not available</h3>
          <p style="margin:0; font-size:12px; line-height:1.75; color:${THEME.bone};">
            The scan result still contains severity counts and finding-level detail. The guidance below is derived from
            those signals and should be treated as a starting point, not as a substitute for application-specific review.
          </p>
        </div>

        <table class="severity-grid" style="margin-top:18px;">
          <tr>
            <td class="severity-cell" style="background:${SEVERITY.critical.bg}; border-color:${SEVERITY.critical.border};">
              <div class="severity-count" style="color:${SEVERITY.critical.color};">${severity.critical}</div>
              <div class="severity-label" style="color:${SEVERITY.critical.color};">Critical</div>
              <div class="severity-note">Fix immediately</div>
            </td>
            <td class="severity-cell" style="background:${SEVERITY.high.bg}; border-color:${SEVERITY.high.border};">
              <div class="severity-count" style="color:${SEVERITY.high.color};">${severity.high}</div>
              <div class="severity-label" style="color:${SEVERITY.high.color};">High</div>
              <div class="severity-note">Prioritize</div>
            </td>
            <td class="severity-cell" style="background:${SEVERITY.medium.bg}; border-color:${SEVERITY.medium.border};">
              <div class="severity-count" style="color:${SEVERITY.medium.color};">${severity.medium}</div>
              <div class="severity-label" style="color:${SEVERITY.medium.color};">Medium</div>
              <div class="severity-note">Plan</div>
            </td>
            <td class="severity-cell" style="background:${SEVERITY.low.bg}; border-color:${SEVERITY.low.border};">
              <div class="severity-count" style="color:${SEVERITY.low.color};">${severity.low}</div>
              <div class="severity-label" style="color:${SEVERITY.low.color};">Low</div>
              <div class="severity-note">Monitor</div>
            </td>
            <td class="severity-cell" style="background:${SEVERITY.info.bg}; border-color:${SEVERITY.info.border};">
              <div class="severity-count" style="color:${THEME.text};">${securityScore}</div>
              <div class="severity-label" style="color:${THEME.muted};">Score</div>
              <div class="severity-note">${safe(riskLevel, "")} risk</div>
            </td>
          </tr>
        </table>

        <div class="card" style="margin-top:18px;">
          <div class="mono faint">Recommended actions</div>
          <ul style="margin:8px 0 0; padding-left:18px; font-size:12px; line-height:1.85;">
            ${severity.critical > 0 ? `<li>Address ${severity.critical} critical ${severity.critical === 1 ? "finding" : "findings"} immediately and verify the fixes with a targeted re-scan.</li>` : ""}
            ${severity.high > 0 ? `<li>Schedule ${severity.high} high-severity ${severity.high === 1 ? "finding" : "findings"} for the current sprint.</li>` : ""}
            ${severity.medium > 0 ? `<li>Plan ${severity.medium} medium-severity ${severity.medium === 1 ? "finding" : "findings"} for the next maintenance window.</li>` : ""}
            <li>Keep scanning in CI so regressions are caught before release.</li>
            <li>Review authentication, authorization, and input handling paths after remediation.</li>
          </ul>
        </div>
      </section>
    `;
  }

  const summary =
    aiAnalysis.executive_summary || aiAnalysis.summary || aiAnalysis.analysis_summary || "";
  const recommendations =
    aiAnalysis.priority_recommendations ||
    aiAnalysis.recommendations ||
    aiAnalysis.suggested_fixes ||
    [];
  const riskAssessment =
    aiAnalysis.overall_risk_assessment ||
    aiAnalysis.risk_assessment ||
    aiAnalysis.threat_analysis ||
    "";
  const aiScore = Number.isFinite(Number(aiAnalysis.security_score))
    ? Number(aiAnalysis.security_score)
    : Number.isFinite(Number(aiAnalysis.risk_score))
      ? Number(aiAnalysis.risk_score)
      : securityScore;
  const aiRiskLevel = aiAnalysis.risk_level || aiAnalysis.severity || riskLevel;
  const threatVectors = aiAnalysis.attack_vectors || aiAnalysis.threat_vectors || [];
  const priorityFindings = aiAnalysis.priority_findings || aiAnalysis.priority_fixes || [];
  const complianceImpact = aiAnalysis.compliance_impact || {};
  const secureCodeExamples = aiAnalysis.secure_code_examples || {};
  const roadmap = aiAnalysis.remediation_roadmap || [];
  const threatCategories = aiAnalysis.threat_categories || {};
  const estimatedFixTime = aiAnalysis.estimated_fix_time || "";
  const modelUsed = aiAnalysis.model_used || "ONYX analysis engine";
  const generatedAt = aiAnalysis.generated_at || "";

  const recommendationList = (Array.isArray(recommendations) ? recommendations : [])
    .slice(0, 8)
    .map((recommendation) => {
      const value =
        typeof recommendation === "object"
          ? recommendation.recommendation ||
            recommendation.text ||
            recommendation.description ||
            JSON.stringify(recommendation)
          : recommendation;
      return `<li>${safeLines(value, "")}</li>`;
    })
    .join("");

  const priorityList = (Array.isArray(priorityFindings) ? priorityFindings : [])
    .slice(0, 5)
    .map((finding, index) => {
      const title =
        typeof finding === "object"
          ? finding.title || finding.name || finding.finding || JSON.stringify(finding)
          : finding;
      const description = typeof finding === "object" ? finding.description : "";
      const severityKey = typeof finding === "object" ? normalizeSeverity(finding) : "info";
      const tone = SEVERITY[severityKey];
      return `
        <div style="border:1px solid ${THEME.border}; border-left:3px solid ${tone.color}; background:${THEME.paperCard}; padding:11px 13px; margin-bottom:8px;">
          <table style="width:100%; border-collapse:collapse;">
            <tr>
              <td style="width:26px; vertical-align:top; font-family:${MONO_FONT}; font-size:10px; color:${THEME.brassDeep};">${String(index + 1).padStart(2, "0")}</td>
              <td style="vertical-align:top;">
                <div style="font-size:12px; color:${THEME.text};">${safe(title, "Priority finding")}</div>
                ${description ? `<div style="font-size:10px; color:${THEME.muted}; line-height:1.55; margin-top:3px;">${safeLines(description, "")}</div>` : ""}
                <div class="mono" style="font-size:8px; color:${tone.color}; margin-top:4px;">${tone.label}</div>
              </td>
            </tr>
          </table>
        </div>
      `;
    })
    .join("");

  const vectorCells = (Array.isArray(threatVectors) ? threatVectors : [])
    .slice(0, 6)
    .map((vector) => {
      const value =
        typeof vector === "object"
          ? vector.name || vector.vector || JSON.stringify(vector)
          : vector;
      return `<td>${safe(value, "Unnamed vector")}</td>`;
    });
  const vectorRows = [];
  for (let index = 0; index < vectorCells.length; index += 2) {
    vectorRows.push(`<tr>${vectorCells[index]}${vectorCells[index + 1] || "<td></td>"}</tr>`);
  }

  const threatCategoryCells = Object.entries(threatCategories)
    .slice(0, 6)
    .map(
      ([category, count]) => `
        <td style="text-align:center;">
          <div style="font-family:${DISPLAY_FONT}; font-size:22px; color:${THEME.text};">${safe(count, "0")}</div>
          <div style="font-size:10px; color:${THEME.muted}; margin-top:3px;">${safe(category, "")}</div>
        </td>
      `
    );
  const threatCategoryRows = [];
  for (let index = 0; index < threatCategoryCells.length; index += 3) {
    threatCategoryRows.push(
      `<tr>${threatCategoryCells[index]}${threatCategoryCells[index + 1] || "<td></td>"}${threatCategoryCells[index + 2] || "<td></td>"}</tr>`
    );
  }

  const roadmapRows = (Array.isArray(roadmap) ? roadmap : [])
    .slice(0, 6)
    .map((step, index) => {
      const title =
        typeof step === "object" ? step.title || step.step || step.action : step;
      const description = typeof step === "object" ? step.description : "";
      return `
        <table class="roadmap-step">
          <tr>
            <td class="roadmap-index">${String(index + 1).padStart(2, "0")}</td>
            <td>
              <div class="roadmap-body">
                <div style="font-size:12px; color:${THEME.text};">${safe(title, "Remediation step")}</div>
                ${description ? `<div style="font-size:10px; color:${THEME.muted}; line-height:1.55; margin-top:3px;">${safeLines(description, "")}</div>` : ""}
              </div>
            </td>
          </tr>
        </table>
      `;
    })
    .join("");

  const codeExampleRows = Object.entries(secureCodeExamples)
    .slice(0, 3)
    .map(
      ([title, code]) => `
        <div style="margin-bottom:12px; border:1px solid ${THEME.border};">
          <div class="mono" style="background:${THEME.paperAlt}; color:${THEME.text}; padding:8px 11px; border-bottom:1px solid ${THEME.border};">${safe(title, "Example")}</div>
          <pre class="code" style="border:none;">${safeCode(code)}</pre>
        </div>
      `
    )
    .join("");

  const complianceImpactCells = Object.entries(complianceImpact)
    .slice(0, 4)
    .map(([framework, impact]) => {
      const value =
        typeof impact === "object"
          ? impact.description || impact.impact || JSON.stringify(impact)
          : impact;
      return `
        <td>
          <div class="mono brass">${safe(framework, "")}</div>
          <div style="font-size:11px; color:${THEME.text}; line-height:1.55; margin-top:5px;">${safeLines(value, "")}</div>
        </td>
      `;
    });
  const complianceImpactRows = [];
  for (let index = 0; index < complianceImpactCells.length; index += 2) {
    complianceImpactRows.push(
      `<tr>${complianceImpactCells[index]}${complianceImpactCells[index + 1] || "<td></td>"}</tr>`
    );
  }

  return `
    <section class="pdf-section html2pdf__page-break">
      ${sectionHeader(
        "05",
        "Intelligence",
        "AI-Powered Security Analysis",
        "Generated context for the scan result, including risk narrative, priority themes, and remediation guidance."
      )}

      <div class="ai-header">
        <table class="ai-header-table">
          <tr>
            <td style="padding-right:18px;">
              <div class="mono brass">Automated security intelligence</div>
              <h3 class="card-title" style="color:${THEME.white}; margin-top:6px;">Assessment context</h3>
              <p style="margin:0; font-size:11px; color:${THEME.faint};">Source: ${safe(modelUsed, "ONYX analysis engine")}</p>
              ${generatedAt ? `<p style="margin:4px 0 0; font-size:10px; color:${THEME.faint};">Generated ${safe(formatDate(generatedAt, true))}</p>` : ""}
            </td>
            <td style="width:96px; padding-right:8px;">
              <div class="ai-stat">
                <div class="value" style="color:${THEME.brass};">${aiScore}</div>
                <div class="label">Score</div>
              </div>
            </td>
            <td style="width:96px;">
              <div class="ai-stat">
                <div class="value" style="color:${riskColorDark}; font-size:18px; padding-top:5px;">${safe(aiRiskLevel, "")}</div>
                <div class="label">Risk</div>
              </div>
            </td>
          </tr>
        </table>

        <div style="margin-top:16px;">
          <div style="display:flex; justify-content:space-between; font-family:${MONO_FONT}; font-size:8px; color:${THEME.faint}; text-transform:uppercase; letter-spacing:1px; margin-bottom:5px;">
            <span>Security health</span><span>${aiScore}%</span>
          </div>
          <div class="bar-track" style="background:${THEME.borderDark};">
            <span class="bar-fill" style="width:${clamp(aiScore)}%; background:${THEME.brass};"></span>
          </div>
          <div style="display:flex; justify-content:space-between; font-family:${MONO_FONT}; font-size:8px; color:${THEME.faint}; margin-top:4px;">
            <span>Critical</span><span>Moderate</span><span>Secure</span>
          </div>
        </div>
        ${estimatedFixTime ? `<div class="mono" style="color:${THEME.faint}; margin-top:12px;">Estimated remediation time: <span style="color:${THEME.bone};">${safe(estimatedFixTime, "")}</span></div>` : ""}
      </div>

      ${
        summary
          ? `<div class="card" style="margin-top:16px;">
              <div class="mono faint">Executive summary</div>
              <p style="margin:8px 0 0; font-size:12px; line-height:1.75;">${safeLines(summary, "")}</p>
            </div>`
          : ""
      }

      ${
        riskAssessment
          ? `<div class="card" style="margin-top:12px; border-left:4px solid ${SEVERITY.high.color};">
              <div class="mono" style="color:${SEVERITY.high.color};">Risk assessment</div>
              <p style="margin:8px 0 0; font-size:12px; line-height:1.75;">${safeLines(riskAssessment, "")}</p>
            </div>`
          : ""
      }

      ${
        priorityList
          ? `<div style="margin-top:20px;"><div class="mono faint" style="margin-bottom:9px;">Priority findings</div>${priorityList}</div>`
          : ""
      }

      ${
        vectorRows.length
          ? `<div style="margin-top:20px;"><div class="mono faint" style="margin-bottom:9px;">Identified attack vectors</div><table class="grid-2">${vectorRows.join("")}</table></div>`
          : ""
      }

      ${
        threatCategoryRows.length
          ? `<div style="margin-top:20px;"><div class="mono faint" style="margin-bottom:9px;">Threat categories</div><table class="grid-2">${threatCategoryRows.join("")}</table></div>`
          : ""
      }

      ${
        recommendationList
          ? `<div class="card" style="margin-top:20px;">
              <div class="mono faint">Recommendations</div>
              <ul style="margin:8px 0 0; padding-left:18px; font-size:12px; line-height:1.85;">${recommendationList}</ul>
            </div>`
          : ""
      }

      ${
        roadmapRows
          ? `<div style="margin-top:20px;"><div class="mono faint" style="margin-bottom:9px;">Remediation roadmap</div>${roadmapRows}</div>`
          : ""
      }

      ${
        codeExampleRows
          ? `<div style="margin-top:20px;"><div class="mono faint" style="margin-bottom:9px;">Secure code examples</div>${codeExampleRows}</div>`
          : ""
      }

      ${
        complianceImpactRows.length
          ? `<div style="margin-top:20px;"><div class="mono faint" style="margin-bottom:9px;">Compliance impact</div><table class="grid-2">${complianceImpactRows.join("")}</table></div>`
          : ""
      }
    </section>
  `;
};

const buildFooter = ({ projectName, reportId, totalFindings, securityScore }) => `
  <section class="pdf-footer">
    <div class="mono brass">ONYX / Document notes</div>
    <div style="font-size:0; line-height:1; white-space:nowrap; margin-top:14px;">
      <span style="display:inline-block; vertical-align:baseline; margin-right:1px;">${onyxMark(21, THEME.brass)}</span><span class="final-wordmark" style="margin:0; line-height:1; font-size:30px;">NYX</span>
    </div>
    <div class="mono" style="color:${THEME.faint}; margin-top:2px;">Security Intelligence Platform</div>

    <div class="rule" style="opacity:0.4; margin-top:24px;"></div>

    <h2 class="display" style="font-size:26px; color:${THEME.white}; margin:0 0 12px;">Methodology</h2>
    <p class="doc-note">
      This report is generated from the stored scan result for the selected revision. Findings are normalized by
      severity, associated with their scanner and source location where available, and mapped to common control
      frameworks for coverage context. The composite score is derived from the severity mix and any generated AI
      assessment included with the report.
    </p>

    <h3 class="display" style="font-size:18px; color:${THEME.brass}; margin:22px 0 8px;">Limitations</h3>
    <p class="doc-note">
      Automated analysis can miss vulnerabilities that require business context, runtime state, or manual review.
      A clean result does not prove the absence of defects. Treat this document as one input to a broader security
      review and re-scan after remediation.
    </p>

    <table class="final-meta">
      <tr>
        <td><div class="mono faint">Project</div><div class="value">${safe(projectName)}</div></td>
        <td><div class="mono faint">Report ID</div><div class="value">${safe(reportId, "Not assigned")}</div></td>
        <td><div class="mono faint">Findings</div><div class="value" style="color:${totalFindings > 0 ? SEVERITY.critical.dark : SEVERITY.low.dark};">${totalFindings}</div></td>
        <td><div class="mono faint">Security score</div><div class="value" style="color:${THEME.brass};">${securityScore}/100</div></td>
      </tr>
    </table>

    <div style="margin-top:20px; border-top:1px solid ${THEME.borderDark}; padding-top:14px;">
      <div class="mono" style="color:${THEME.brass};">Confidential</div>
      <p style="font-size:10px; line-height:1.7; color:${THEME.faint}; margin:7px 0 0; max-width:600px;">
        This document contains sensitive security information. Distribution should be limited to authorized personnel.
        Unauthorized disclosure may result in legal action.
      </p>
      <p class="mono" style="font-size:8px; color:${THEME.dim}; margin-top:14px;">
        &copy; ${new Date().getFullYear()} ONYX Security Intelligence Platform
      </p>
    </div>
  </section>
`;

export const generateViewPDF = async ({ report, aiAnalysis, reportId, setIsGenerating, toast }) => {
  setIsGenerating(true);
  try {
    const allFindings = getAllFindings(report);
    const severity = severityCountsFor(report, allFindings);
    const severityTotal = SEVERITY_ORDER.reduce((total, key) => total + severity[key], 0);
    const totalFindings = Math.max(
      Number(report?.total_findings) || 0,
      severityTotal,
      allFindings.length
    );

    const aiScore = Number(aiAnalysis?.security_score);
    const computedScore =
      totalFindings === 0
        ? 100
        : Math.max(
            0,
            100 -
              (severity.critical * 20 +
                severity.high * 10 +
                severity.medium * 3 +
                severity.low * 1)
          );
    const securityScore = clamp(Number.isFinite(aiScore) ? aiScore : computedScore);
    const securityGrade =
      securityScore >= 90
        ? "A+"
        : securityScore >= 80
          ? "A"
          : securityScore >= 70
            ? "B"
            : securityScore >= 60
              ? "C"
              : securityScore >= 50
                ? "D"
                : "F";

    let riskLevel;
    let riskColor;
    let riskColorDark;
    let riskDescription;
    if (severity.critical > 0) {
      riskLevel = "Critical";
      riskColor = SEVERITY.critical.color;
      riskColorDark = SEVERITY.critical.dark;
      riskDescription = "Immediate action required. Critical vulnerabilities were reported in this result.";
    } else if (severity.high > 3) {
      riskLevel = "High";
      riskColor = SEVERITY.high.color;
      riskColorDark = SEVERITY.high.dark;
      riskDescription = "Priority remediation is needed across multiple high-severity findings.";
    } else if (severity.high > 0) {
      riskLevel = "Medium";
      riskColor = SEVERITY.medium.color;
      riskColorDark = SEVERITY.medium.dark;
      riskDescription = "High-severity issues are present and should be scheduled for remediation.";
    } else if (severity.medium > 0) {
      riskLevel = "Low";
      riskColor = SEVERITY.low.color;
      riskColorDark = SEVERITY.low.dark;
      riskDescription = "Minor issues were identified. Continue monitoring and routine maintenance.";
    } else {
      riskLevel = "Secure";
      riskColor = SEVERITY.low.color;
      riskColorDark = SEVERITY.low.dark;
      riskDescription = "No significant vulnerabilities were reported in this scan.";
    }

    const gradeColor =
      securityScore >= 70
        ? THEME.brassDeep
        : securityScore >= 50
          ? SEVERITY.high.color
          : SEVERITY.critical.color;
    const gradeColorDark =
      securityScore >= 70
        ? THEME.brass
        : securityScore >= 50
          ? SEVERITY.high.dark
          : SEVERITY.critical.dark;

    const projectName = asText(report?.project_name, "Unassigned project");
    const generatedAt = formatDate(new Date().toISOString(), true);

    const findingsBySeverity = SEVERITY_ORDER.reduce((groups, key) => {
      groups[key] = allFindings.filter((finding) => normalizeSeverity(finding) === key);
      return groups;
    }, {});

    const coverPage = buildCover({
      projectName,
      report,
      reportId,
      securityScore,
      securityGrade,
      gradeColorDark,
      riskLevel,
      riskColorDark,
      severity,
      totalFindings,
      generatedAt,
    });

    const tocPage = buildToc({
      projectName,
      reportId,
      totalFindings,
      securityScore,
    });

    const summaryPage = buildSummary({
      report,
      projectName,
      reportId,
      securityScore,
      securityGrade,
      gradeColor,
      riskLevel,
      riskColor,
      riskDescription,
      severity,
      totalFindings,
    });

    const findingsPage = buildFindings({ findings: allFindings, totalFindings });
    const compliancePage = buildCompliance({ findings: allFindings });
    const remediationPage = buildRemediation({
      severity,
      findingsBySeverity,
    });
    const aiPage = buildAiAnalysis({
      aiAnalysis,
      severity,
      securityScore,
      riskLevel,
      riskColorDark,
    });
    const footerPage = buildFooter({
      projectName,
      reportId,
      totalFindings,
      securityScore,
    });

    const pdfContent = document.createElement("div");
    pdfContent.className = "pdf-doc";
    pdfContent.style.background = THEME.paper;
    pdfContent.innerHTML = `
      <style>${PDF_CSS}</style>
      ${coverPage}
      ${tocPage}
      ${summaryPage}
      ${findingsPage}
      ${compliancePage}
      ${remediationPage}
      ${aiPage}
      ${footerPage}
    `;

    await generatePDF(pdfContent, {
      filename: `ONYX-Security-Report-${String(projectName).replace(/[^\w.-]+/g, "-")}-${
        new Date().toISOString().split("T")[0]
      }.pdf`,
      format: "a4",
      orientation: "portrait",
      margin: 0,
      backgroundColor: THEME.paper,
    });

    toast.success("Security report generated.");
  } catch (error) {
    console.error("PDF generation error:", error);
    toast.error("Failed to generate PDF: " + (error.message || "Unknown error"));
  } finally {
    setIsGenerating(false);
  }
};
