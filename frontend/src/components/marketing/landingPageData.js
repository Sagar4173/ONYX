export const scanners = [
  {
    name: "Semgrep",
    category: "SAST",
    description: "Static analysis for multiple languages",
    what: "Bundled in the backend Docker image; runs Semgrep rules across supported languages and uses Semgrep on PATH for local CLI scans.",
  },
  {
    name: "Bandit",
    category: "SAST",
    description: "Python security linter",
    what: "Ships with the backend and detects common Python security issues including SQL injection, command injection, hardcoded passwords, and insecure deserialization.",
  },
  {
    name: "CodeQL",
    category: "SAST",
    description: "Semantic code analysis",
    what: "Bundled in the backend Docker image with query packs for semantic code analysis; local CLI runs it when the CodeQL CLI is on PATH.",
  },
  {
    name: "AI App Security",
    category: "SAST",
    description: "Built-in OWASP LLM and MCP checks",
    what: "Built-in deterministic checks for prompt-injection paths, unsafe model-output sinks, risky model loading, leaked provider keys, sensitive prompt logging, and unsafe MCP server configuration in AI applications.",
  },
  {
    name: "GitLeaks",
    category: "Secrets",
    description: "Secret detection engine",
    what: "Detects hardcoded secrets, API keys, tokens, and credentials in repositories using entropy analysis and pattern matching.",
  },
  {
    name: "Detect Secrets",
    category: "Secrets",
    description: "Entropy-based secret detection",
    what: "Ships with the backend requirements and finds high-entropy strings, private keys, cloud credentials, OAuth tokens, and database connection strings.",
  },
  {
    name: "SOPS",
    category: "Secrets",
    description: "Encrypted configuration audit",
    what: "Validates SOPS configuration and key setup, and flags sensitive configuration files that should be encrypted but are stored in plaintext. Bundled in the backend Docker image and uses the SOPS CLI on PATH for local scans.",
  },
  {
    name: "Safety",
    category: "SCA",
    description: "Dependency vulnerability check",
    what: "Ships with the backend requirements and checks Python dependencies against known vulnerability data, reporting insecure versions.",
  },
  {
    name: "Dependency Governance",
    category: "SCA",
    description: "Dependency policy enforcement",
    what: "Built-in checks against a blocklist of malicious or deprecated packages, disallowed licenses, and known vulnerable version ranges.",
  },
  {
    name: "Trivy",
    category: "Container",
    description: "Container and filesystem scanner",
    what: "Bundled in the backend Docker image; scans container images, filesystems, and repositories for vulnerable OS packages, language libraries, and misconfigurations and uses Trivy on PATH for local scans.",
  },
  {
    name: "OWASP ZAP",
    category: "DAST",
    description: "Web application scanner",
    what: "Bundled in the backend Docker image with a headless Java runtime; runs dynamic application security testing against an allowlisted target URL and uses ZAP on PATH for local CLI scans.",
  },
  {
    name: "Nuclei",
    category: "DAST",
    description: "Template-based scanner",
    what: "Bundled in the backend Docker image with pinned templates; probes allowlisted targets for known CVEs, misconfigurations, and exposed services and runs locally when Nuclei is on PATH.",
  },
  {
    name: "Checkov",
    category: "IaC",
    description: "Infrastructure scanner",
    what: "Bundled in the backend Docker image; scans Terraform, CloudFormation, Kubernetes, Dockerfile, and ARM templates for misconfigurations and runs locally when Checkov is on PATH.",
  },
  {
    name: "Lynis",
    category: "IaC",
    description: "System hardening audit",
    what: "Bundled in the backend Docker image; performs Unix system configuration analysis and hardening checks when explicit host-audit opt-in is enabled, and uses Lynis on PATH for local CLI scans.",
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
  { name: "OWASP Top 10" },
  { name: "SOC 2" },
  { name: "PCI-DSS" },
  { name: "HIPAA" },
  { name: "GDPR" },
  { name: "ISO 27001" },
  { name: "NIST CSF" },
  { name: "NIST" },
  { name: "SOX" },
  { name: "CIS" },
];
