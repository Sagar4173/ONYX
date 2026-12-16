import {
  ShieldCheckIcon,
  BoltIcon,
  CpuChipIcon,
  ChartBarIcon,
  LockClosedIcon,
  CodeBracketIcon,
  CheckCircleIcon,
  RocketLaunchIcon,
} from "@heroicons/react/24/outline";

export const features = [
  {
    title: "AI-assisted analysis",
    description:
      "Narratives, risk context, and remediation guidance come from the AI provider chain you configure, with deterministic scoring kept in code.",
    icon: CpuChipIcon,
    stats: "5 providers",
    details: [
      "Default chain: Gemini, Groq, OpenRouter, and local Ollama; legacy OpenAI can also be configured",
      "Deterministic risk and security scores computed from scanner findings",
      "One structured analysis call per scan instead of a prompt fan-out",
      "Severity-prioritized top-N remediation enrichment when a provider is configured",
      "Graceful fallback narrative when every provider is unavailable",
    ],
  },
  {
    title: "14 scanner integrations",
    description:
      "SAST, secrets, SCA, DAST, container, IaC, and built-in AI-app checks report into one consistent finding model.",
    icon: ShieldCheckIcon,
    stats: "14",
    details: [
      "Core: Semgrep, Bandit, Safety, GitLeaks, Detect-Secrets, SOPS, plus built-in AI App Security and Dependency Governance",
      "Optional binaries: CodeQL, Trivy, OWASP ZAP, Nuclei, Checkov, and Lynis",
      "Parallel execution with per-scanner availability and graceful degradation",
      "External binaries must be installed on the host; /health reports what is available",
      "Unified findings with severity, rule, file path, and line context",
    ],
  },
  {
    title: "PR security gate",
    description:
      "Fail a pull request only on new critical or high findings in changed files, using the fixed gate-v1 profile.",
    icon: BoltIcon,
    stats: "gate-v1",
    details: [
      "Changed-files-only scan through disposable file mirrors",
      "Semgrep, Bandit, GitLeaks, and Detect-Secrets profile with inline suppressions disabled",
      "GitHub App check runs resolve PR base and head server-side",
      "SARIF 2.1.0 export from the API and CLI",
      "Fail closed on clone and scanner errors by default",
    ],
  },
  {
    title: "Validated fixes",
    description:
      "onyx fix proposes a patch for a local finding, prints the diff, and only edits files when you pass --apply.",
    icon: CodeBracketIcon,
    stats: "--apply",
    details: [
      "Dry run by default: diff printed, working tree untouched",
      "--apply rewrites the file, re-scans it, and restores original bytes if verification fails",
      "--all handles a severity-ordered batch of up to 10 findings (default 5)",
      "--run-tests or --test-command adds a bounded repository test run",
      "Hosted auto-fix proposals stay approval-gated before any pull request is opened",
    ],
  },
  {
    title: "Secret response workflow",
    description:
      "Secret detections are tracked per project and resolved through a human response record, not an automatic edit.",
    icon: LockClosedIcon,
    stats: "5 states",
    details: [
      "needs_review, confirmed, rotated, false_positive, and accepted_risk",
      "Curated revoke-first guidance for each detection type",
      "Bounded evidence notes, references, owners, and per-record timelines",
      "Revision-guarded updates and SECRET_RESPONSE_UPDATED audit events",
      "ONYX records human evidence; it never validates, rotates, or revokes a credential",
    ],
  },
  {
    title: "Evidence and enterprise controls",
    description:
      "Scoped access, verifiable audit records, SBOM export, and compliance mapping reports for the work your team has to prove.",
    icon: ChartBarIcon,
    stats: "MCP + API",
    details: [
      "Role-based access, TOTP 2FA, Google SSO, and hashed scoped API tokens",
      "Audit log event-hash verification and configurable retention policies",
      "SBOM export in SPDX and CycloneDX; JSON, PDF, and CSV reports",
      "Compliance mappings and reports; these do not certify an organization",
      "stdio MCP server and local CLI for gate, scans, fixes, and pre-push hooks",
    ],
  },
];

export const securityMetrics = [
  { label: "Scans Completed", icon: CheckCircleIcon, key: "scans" },
  { label: "Findings Recorded", icon: ShieldCheckIcon, key: "vulnerabilities" },
  { label: "Registered Users", icon: CodeBracketIcon, key: "users" },
  { label: "Platform Uptime", icon: RocketLaunchIcon, key: "uptime" },
];

export const scanners = [
  {
    name: "Semgrep",
    icon: "🔍",
    category: "SAST",
    description: "Static analysis for multiple languages",
    what: "Runs Semgrep rules across supported languages to detect security patterns and code issues.",
  },
  {
    name: "Bandit",
    icon: "🐍",
    category: "SAST",
    description: "Python security linter",
    what: "Ships with the backend and detects common Python security issues including SQL injection, command injection, hardcoded passwords, and insecure deserialization.",
  },
  {
    name: "CodeQL",
    icon: "🔬",
    category: "SAST",
    description: "Semantic code analysis",
    what: "Runs CodeQL queries for semantic code analysis where the CodeQL CLI is installed on the host.",
  },
  {
    name: "AI App Security",
    icon: "🤖",
    category: "SAST",
    description: "Built-in OWASP LLM and MCP checks",
    what: "Built-in deterministic checks for prompt-injection paths, unsafe model-output sinks, risky model loading, leaked provider keys, sensitive prompt logging, and unsafe MCP server configuration in AI applications.",
  },
  {
    name: "GitLeaks",
    icon: "🔑",
    category: "Secrets",
    description: "Secret detection engine",
    what: "Detects hardcoded secrets, API keys, tokens, and credentials in repositories using entropy analysis and pattern matching.",
  },
  {
    name: "Detect Secrets",
    icon: "🕵️",
    category: "Secrets",
    description: "Entropy-based secret detection",
    what: "Ships with the backend requirements and finds high-entropy strings, private keys, cloud credentials, OAuth tokens, and database connection strings.",
  },
  {
    name: "SOPS",
    icon: "🔐",
    category: "Secrets",
    description: "Encrypted configuration audit",
    what: "Validates SOPS configuration and key setup, and flags sensitive configuration files that should be encrypted but are stored in plaintext. Uses the SOPS CLI when installed.",
  },
  {
    name: "Safety",
    icon: "📦",
    category: "SCA",
    description: "Dependency vulnerability check",
    what: "Ships with the backend requirements and checks Python dependencies against known vulnerability data, reporting insecure versions.",
  },
  {
    name: "Dependency Governance",
    icon: "📜",
    category: "SCA",
    description: "Dependency policy enforcement",
    what: "Built-in checks against a blocklist of malicious or deprecated packages, disallowed licenses, and known vulnerable version ranges.",
  },
  {
    name: "Trivy",
    icon: "🐳",
    category: "Container",
    description: "Container and filesystem scanner",
    what: "Scans container images, filesystems, and repositories for vulnerable OS packages, language libraries, and misconfigurations where Trivy is installed.",
  },
  {
    name: "OWASP ZAP",
    icon: "🕷️",
    category: "DAST",
    description: "Web application scanner",
    what: "Dynamic application security testing against an allowlisted target URL using OWASP ZAP where the tool is installed.",
  },
  {
    name: "Nuclei",
    icon: "🎯",
    category: "DAST",
    description: "Template-based scanner",
    what: "Probes allowlisted targets for known CVEs, misconfigurations, and exposed services using Nuclei templates where the binary is installed.",
  },
  {
    name: "Checkov",
    icon: "🏗️",
    category: "IaC",
    description: "Infrastructure scanner",
    what: "Scans Terraform, CloudFormation, Kubernetes, and ARM templates for misconfigurations where Checkov is installed.",
  },
  {
    name: "Lynis",
    icon: "🖥️",
    category: "IaC",
    description: "System hardening audit",
    what: "Performs Unix system configuration analysis and hardening checks where Lynis is installed on the host.",
  },
];

export const pricingPlans = [
  {
    name: "Hosted",
    price: "$0",
    period: "no billing",
    description:
      "Use the public deployment at onyx.ajuna.website. There are no paid plans, trials, or billing.",
    cta: "Create account",
    action: "register",
    popular: true,
    features: [
      "Email-verified account registration",
      "Project scans, reports, and PR gate API",
      "API tokens, TOTP 2FA, and Google SSO",
      "Compliance mapping and SBOM reports",
      "Secret response workflow and audit history",
    ],
  },
  {
    name: "Self-hosted",
    price: "$0",
    period: "software",
    description:
      "Run the same stack on your own infrastructure with Docker Compose, MongoDB 7+, and an optional Ollama model. You pay only your own infrastructure and provider costs.",
    cta: "Read the docs",
    action: "docs",
    popular: false,
    features: [
      "Backend and frontend Dockerfiles with a Docker Compose stack",
      "Deployment scripts for Oracle Cloud and EC2/Jenkins fallback",
      "Local AI through Ollama when configured",
      "Optional Redis shared state for multiple workers",
      "Your own database, storage, and AI provider keys",
    ],
  },
  {
    name: "Source",
    price: "$0",
    period: "repository",
    description: "Inspect, run, and extend the platform from the public repository.",
    cta: "View on GitHub",
    action: "github",
    popular: false,
    features: [
      "Full backend, frontend, CLI, and MCP source",
      "GitHub Actions CI and CodeQL configuration",
      "Deployment scripts and operator documentation",
      "Issue tracker for bugs and security reports",
      "Documented limitations and production checklist",
    ],
  },
];

export const complianceFrameworks = [
  { name: "OWASP Top 10", icon: "🛡️" },
  { name: "SOC 2", icon: "🔒" },
  { name: "PCI-DSS", icon: "💳" },
  { name: "HIPAA", icon: "🏥" },
  { name: "GDPR", icon: "🇪🇺" },
  { name: "ISO 27001", icon: "📋" },
  { name: "NIST CSF", icon: "🏛️" },
  { name: "NIST", icon: "📐" },
  { name: "SOX", icon: "📊" },
  { name: "CIS", icon: "⚙️" },
];

export const platformHighlights = [
  {
    category: "Accountability",
    title: "Evidence stays attached",
    description:
      "Every finding keeps scanner, rule, and location context. Secret responses carry owner, evidence, and timeline entries, and audit events can be hash-verified.",
  },
  {
    category: "Security",
    title: "Safe defaults, honest limits",
    description:
      "Stored Jira API tokens use Fernet field encryption, API tokens are hashed, scoped, and optionally IP-allowlisted, and Jira calls are SSRF-validated. ONYX never auto-rotates secrets.",
  },
  {
    category: "Developer workflow",
    title: "Fits the tools you use",
    description:
      "Run the gate-v1 check in GitHub Actions or as a GitHub App check run, apply validated local fixes with onyx fix, or connect coding agents through the stdio MCP server.",
  },
];

export const fixSuggestions = {
  sql: {
    title: "SQL Injection Vulnerability",
    severity: "Critical",
    problem:
      "User input is directly interpolated into an SQL query string, allowing attackers to manipulate the query structure.",
    fix: '// BEFORE - VULNERABLE\nconst query = `SELECT * FROM users WHERE id = ${userId}`;\n\n// AFTER - FIXED\nconst query = "SELECT * FROM users WHERE id = ?";\ndb.execute(query, [userId]);',
    explanation:
      "Use parameterized queries instead of string interpolation. Parameterized queries escape user input automatically, preventing SQL injection attacks. This is the single most effective defense against SQL injection.",
  },
  secret: {
    title: "Hardcoded API Secret",
    severity: "High",
    problem:
      "An API secret key is hardcoded directly in the source code. Anyone with access to the repository can use this key.",
    fix: '// BEFORE - VULNERABLE\nconst API_KEY = "sk_live_abc123xyz";\n\n// AFTER - FIXED\nconst API_KEY = process.env.API_KEY;\n\n// BEST - USE SECRETS MANAGER\nconst API_KEY = await secretsManager.getSecret("api-key");',
    explanation:
      "Never hardcode secrets in source code. Use environment variables for local development. For production, use a secrets manager like HashiCorp Vault or AWS Secrets Manager. Rotate the exposed credential first.",
  },
};
