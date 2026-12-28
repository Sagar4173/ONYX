/**
 * Documentation Page - ONYX Security Platform
 * Setup guides and the current API surface
 */
import { motion, AnimatePresence } from "framer-motion";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  BookOpenIcon,
  CodeBracketIcon,
  RocketLaunchIcon,
  ShieldCheckIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  PuzzlePieceIcon,
  KeyIcon,
  ClipboardDocumentIcon,
  CheckIcon,
} from "@heroicons/react/24/outline";
import { OnyxLockup } from "../common";
import QuickStartSection from "./docs/QuickStartSection";
import { CodeBlock } from "./primitives";
import { CLI_INSTALL_COMMAND, fieldManualIntents } from "./fieldManualData";

const intentById = Object.fromEntries(fieldManualIntents.map((intent) => [intent.id, intent]));

const commandsFor = (intentId, commandIds) => {
  const intent = intentById[intentId];
  if (!intent) return [];
  return intent.commands.filter((command) => commandIds.includes(command.id));
};

const localWorkflowBlocks = [
  {
    id: "local-scan",
    intentId: "before-push",
    commandIds: ["scan", "scan-staged"],
  },
  {
    id: "pre-push-hook",
    intentId: "before-push",
    commandIds: ["hooks-install"],
  },
  {
    id: "local-fix",
    intentId: "local-fix",
    commandIds: ["fix-dry", "fix-apply", "fix-tests"],
  },
  {
    id: "self-host",
    intentId: "self-host",
    commandIds: ["clone", "cd", "env", "compose"],
  },
];

const DocumentationPage = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [copiedCode, setCopiedCode] = useState(null);

  useEffect(() => {
    const id = location.hash.replace(/^#/, "");
    if (!id) return undefined;
    const frame = requestAnimationFrame(() => {
      const target = document.getElementById(id);
      if (!target) return;
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
      target.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
    });
    return () => cancelAnimationFrame(frame);
  }, [location.hash]);

  const copyToClipboard = (code, id) => {
    navigator.clipboard.writeText(code);
    setCopiedCode(id);
    setTimeout(() => setCopiedCode(null), 2000);
  };

  const categories = [
    {
      title: "Getting Started",
      icon: RocketLaunchIcon,
      items: [
        { title: "Quick Start", desc: "Account, API token, first scan" },
        { title: "Account Security", desc: "Sessions, TOTP 2FA, Google SSO" },
        { title: "First Scan", desc: "Repository URL and scanner options" },
        { title: "Reading Findings", desc: "Severity, rule, location, evidence" },
      ],
    },
    {
      title: "Security Scanners",
      icon: ShieldCheckIcon,
      items: [
        { title: "SAST", desc: "Semgrep, Bandit, CodeQL, AI App Security" },
        { title: "Secrets", desc: "GitLeaks, Detect Secrets, SOPS" },
        { title: "Dependencies and Containers", desc: "Safety, Dependency Governance, Trivy" },
        { title: "DAST and IaC", desc: "OWASP ZAP, Nuclei, Checkov, Lynis" },
        { title: "Availability", desc: "Bundled in Docker; /health reports live availability" },
      ],
    },
    {
      title: "Workflow and Automation",
      icon: PuzzlePieceIcon,
      items: [
        { title: "PR Gate", desc: "gate-v1 changed-files policy" },
        { title: "GitHub Actions and App", desc: "Check runs and SARIF output" },
        { title: "CLI and MCP", desc: "Local scan, fix, hooks, and agents" },
        { title: "Secret Response", desc: "Project-scoped human evidence workflow" },
      ],
    },
    {
      title: "API Reference",
      icon: CodeBracketIcon,
      items: [
        { title: "Authentication", desc: "JWT sessions and scoped API tokens" },
        { title: "Projects API", desc: "Repository configuration" },
        { title: "Scans API", desc: "Trigger and inspect scans" },
        { title: "Reports API", desc: "Findings, downloads, and SBOM" },
      ],
    },
  ];

  const codeExamples = {
    curl: `curl -X POST "https://onyx.ajuna.website/api/advanced-scanning/scan/comprehensive" \\
  -H "Authorization: Bearer YOUR_API_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "repository_url": "https://github.com/your-org/your-repo"
  }'`,
    python: `import requests

API_TOKEN = "your_api_token"
BASE_URL = "https://onyx.ajuna.website/api"

response = requests.post(
    f"{BASE_URL}/advanced-scanning/scan/comprehensive",
    headers={"Authorization": f"Bearer {API_TOKEN}"},
    json={
        "repository_url": "https://github.com/your-org/your-repo"
    }
)

scan = response.json()
print(f"Scan started: {scan['scan_id']}")`,
    javascript: `const response = await fetch(
  'https://onyx.ajuna.website/api/advanced-scanning/scan/comprehensive',
  {
    method: 'POST',
    headers: {
      'Authorization': 'Bearer YOUR_API_TOKEN',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      repository_url: 'https://github.com/your-org/your-repo'
    }),
  }
);

const scan = await response.json();
console.log('Scan started:', scan.scan_id);`,
  };

  const [selectedLang, setSelectedLang] = useState("curl");

  const endpoints = [
    {
      method: "POST",
      path: "/advanced-scanning/scan/comprehensive",
      desc: "Run a full scan on a repository",
    },
    {
      method: "GET",
      path: "/advanced-scanning/scan/{scan_id}/findings",
      desc: "List the findings for a scan",
    },
    { method: "GET", path: "/projects/", desc: "List all projects" },
    { method: "POST", path: "/projects/", desc: "Create a project with a repository URL" },
    {
      method: "GET",
      path: "/reports/{report_id}",
      desc: "Get a detailed scan report",
    },
    {
      method: "GET",
      path: "/reports/{report_id}/download?format=json|pdf|csv",
      desc: "Download a report (JSON, PDF, or CSV)",
    },
    {
      method: "POST",
      path: "/ci/gate",
      desc: "Create a gate-v1 pull-request run",
    },
    {
      method: "GET",
      path: "/ci/gate/{gate_id}/sarif",
      desc: "Download SARIF 2.1.0 for a gate run",
    },
    {
      method: "PATCH",
      path: "/secret-history/{record_id}/response",
      desc: "Record a human secret response",
    },
  ];

  const automation = [
    {
      title: "PR gate",
      id: "pr-gate",
      intentId: "pull-request",
      commandIds: ["gate", "gate-sarif"],
      description:
        "gate-v1 scans changed files only, fails on new critical or high findings, and exports SARIF 2.1.0. Use POST /api/ci/gate from any CI, the GitHub Actions workflow, or the GitHub App check run.",
    },
    {
      title: "CI gate API",
      id: "ci-gate-api",
      intentId: "ci-pipeline",
      commandIds: ["create", "poll", "sarif"],
      description:
        "Create a gate-v1 run, poll it to a terminal status, then download SARIF 2.1.0. The CLI wraps this workflow with onyx gate.",
    },
    {
      title: "Local CLI",
      description:
        "Use onyx scan, onyx gate, onyx hooks, and onyx mcp from the installed CLI. From the backend/ directory of the ONYX checkout after backend setup, onyx fix prints a diff for the top finding by default; --apply writes and re-scans, --apply --tests also runs repository tests, and --rule-id/--file target a specific finding.",
    },
    {
      title: "MCP server",
      id: "mcp",
      intentId: "mcp",
      commandIds: ["mcp-start", "mcp-config"],
      description:
        "The stdio MCP server exposes local scan plus project, report, and gate API tools. Using onyx mcp from the backend/ directory of the ONYX checkout after backend setup also exposes local fix. Test execution is intentionally not exposed over MCP.",
    },
    {
      title: "Secret response",
      description:
        "Secret detections are project-scoped and move through five human response states with evidence notes and audit events. ONYX never validates, rotates, or revokes a credential.",
    },
  ];

  const methodColors = {
    GET: "text-green-300 bg-green-500/10 border border-green-500/20",
    POST: "text-brass-300 bg-brass-500/10 border border-brass-500/20",
    PUT: "text-orange-300 bg-orange-500/10 border border-orange-500/20",
    PATCH: "text-orange-300 bg-orange-500/10 border border-orange-500/20",
    DELETE: "text-red-300 bg-red-500/10 border border-red-500/20",
  };

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      {/* Header */}
      <header className="fixed top-0 left-0 right-0 z-50 border-b border-gray-800/70 bg-gray-950/95">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <Link to="/" className="group flex items-center gap-4 text-white">
            <OnyxLockup size={40} tagline={false} />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
              Docs
            </span>
          </Link>
          <div className="flex items-center gap-4">
            <button
              onClick={() => navigate(-1)}
              className="flex items-center gap-2 text-gray-400 hover:text-white transition-colors"
            >
              <ArrowLeftIcon className="w-4 h-4" />
              <span>Back</span>
            </button>
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        {/* Hero */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
          className="pt-28 pb-16 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-6">
              <div>
                <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-onyx bg-brass-500/10 border border-brass-500/20 mb-4">
                  <BookOpenIcon className="w-4 h-4 text-brass-300" />
                  <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                    Documentation
                  </span>
                </div>
                <h1 className="font-display text-3xl md:text-4xl leading-[1.05] tracking-tight mb-2">
                  ONYX Documentation
                </h1>
                <p className="text-gray-400 max-w-xl">
                  Setup and API guides for scanning, PR gates, the CLI and MCP server, and the
                  secret response workflow. The endpoint summary below covers common operations;
                  where a deployment enables API docs, its generated OpenAPI schema is
                  authoritative.
                </p>
              </div>
              <div className="flex gap-3">
                <Link
                  to="/register"
                  className="px-5 py-2.5 rounded-onyx bg-brass-400 text-gray-950 font-medium hover:bg-brass-300 transition-colors"
                >
                  Create account
                </Link>
                <a
                  href="https://github.com/Sagar4173/ONYX"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="px-5 py-2.5 rounded-onyx border border-gray-800 bg-[#0b0c0d] text-gray-300 hover:text-white hover:border-gray-700 transition-colors flex items-center gap-2"
                >
                  GitHub
                  <ArrowRightIcon className="w-4 h-4" />
                </a>
              </div>
            </div>
          </div>
        </motion.section>

        <QuickStartSection />

        {/* Categories */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.1 }}
          className="py-12 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <motion.div
              initial="hidden"
              animate="visible"
              variants={{
                visible: { transition: { staggerChildren: 0.08 } },
              }}
              className="grid md:grid-cols-2 lg:grid-cols-4 gap-6"
            >
              {categories.map((cat, i) => (
                <motion.div
                  key={i}
                  variants={{
                    hidden: { opacity: 0, y: 15 },
                    visible: { opacity: 1, y: 0 },
                  }}
                  className="p-6 rounded-panel bg-[#0e1011] border border-gray-800/80"
                >
                  <cat.icon className="w-8 h-8 text-brass-300 mb-4" />
                  <h3 className="font-display text-lg tracking-tight mb-3">{cat.title}</h3>
                  <ul className="space-y-2">
                    {cat.items.map((item, j) => (
                      <li key={j} className="text-sm">
                        <span className="text-gray-300">{item.title}</span>
                        <span className="text-gray-600 ml-1">— {item.desc}</span>
                      </li>
                    ))}
                  </ul>
                </motion.div>
              ))}
            </motion.div>
          </div>
        </motion.section>

        {/* Account and API setup */}
        <motion.section
          id="account-setup"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.2 }}
          className="scroll-mt-24 py-12 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <h2 className="font-display text-2xl tracking-tight mb-6">Account and API setup</h2>

            <motion.div
              initial="hidden"
              animate="visible"
              variants={{
                visible: { transition: { staggerChildren: 0.1 } },
              }}
              className="grid md:grid-cols-3 gap-6"
            >
              <motion.div
                variants={{
                  hidden: { opacity: 0, y: 15 },
                  visible: { opacity: 1, y: 0 },
                }}
                className="p-6 rounded-panel bg-brass-500/[0.04] border border-brass-500/20"
              >
                <div className="w-10 h-10 rounded-onyx border border-brass-500/25 bg-brass-500/10 flex items-center justify-center text-brass-300 font-mono text-sm mb-4">
                  1
                </div>
                <h3 className="font-display text-lg tracking-tight mb-2">Create Account</h3>
                <p className="text-gray-400 text-sm mb-3">
                  Register and verify your email address to get a session.
                </p>
                <Link
                  to="/register"
                  className="text-brass-300 text-sm hover:underline flex items-center gap-1"
                >
                  Create account <ArrowRightIcon className="w-3 h-3" />
                </Link>
              </motion.div>

              <motion.div
                variants={{
                  hidden: { opacity: 0, y: 15 },
                  visible: { opacity: 1, y: 0 },
                }}
                className="p-6 rounded-panel bg-bronze-500/[0.04] border border-bronze-500/20"
              >
                <div className="w-10 h-10 rounded-onyx border border-bronze-500/25 bg-bronze-500/10 flex items-center justify-center text-bronze-200 font-mono text-sm mb-4">
                  2
                </div>
                <h3 className="font-display text-lg tracking-tight mb-2">Create API Token</h3>
                <p className="text-gray-400 text-sm mb-3">
                  Token management is API-only; there is no dashboard API Keys screen. Create a
                  scoped token with a JWT session.
                </p>
                <span className="text-bronze-200 text-sm flex items-center gap-1">
                  <KeyIcon className="w-3 h-3" /> POST /api/auth/api-tokens
                </span>
              </motion.div>

              <motion.div
                variants={{
                  hidden: { opacity: 0, y: 15 },
                  visible: { opacity: 1, y: 0 },
                }}
                className="p-6 rounded-panel bg-green-500/[0.04] border border-green-500/20"
              >
                <div className="w-10 h-10 rounded-onyx border border-green-500/25 bg-green-500/10 flex items-center justify-center text-green-300 font-mono text-sm mb-4">
                  3
                </div>
                <h3 className="font-display text-lg tracking-tight mb-2">Start Scanning</h3>
                <p className="text-gray-400 text-sm mb-3">
                  Call the scan API, run the CLI, or wire the gate into CI.
                </p>
                <span className="text-green-300 text-sm flex items-center gap-1">
                  <CheckIcon className="w-3 h-3" /> POST /api/advanced-scanning/scan/comprehensive
                </span>
              </motion.div>
            </motion.div>

            <p className="mt-4 text-gray-500 text-sm">
              Token scopes: <code className="text-gray-400">read:scans</code>,{" "}
              <code className="text-gray-400">write:scans</code>,{" "}
              <code className="text-gray-400">read:reports</code>,{" "}
              <code className="text-gray-400">write:reports</code>,{" "}
              <code className="text-gray-400">read:projects</code>,{" "}
              <code className="text-gray-400">write:projects</code>,{" "}
              <code className="text-gray-400">read:gate</code>,{" "}
              <code className="text-gray-400">write:gate</code>, and{" "}
              <code className="text-gray-400">read:analytics</code>. Tokens are stored as a SHA-256
              hash and can be restricted to an IP allowlist.
            </p>
          </div>
        </motion.section>

        {/* Code Examples */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.3 }}
          className="py-12 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <h2 className="font-display text-2xl tracking-tight mb-6">Start a Scan</h2>

            <div className="rounded-panel bg-[#0e1011] border border-gray-800/80 overflow-hidden">
              {/* Language Tabs */}
              <div className="flex flex-wrap items-center gap-1 px-4 pt-4 border-b border-gray-800/70 pb-2">
                {["curl", "python", "javascript"].map((lang) => (
                  <button
                    key={lang}
                    onClick={() => setSelectedLang(lang)}
                    className={`px-4 py-2 rounded-onyx text-sm font-medium transition-colors ${
                      selectedLang === lang
                        ? "bg-brass-500/10 text-brass-300 border border-brass-500/20"
                        : "text-gray-400 hover:text-white border border-transparent"
                    }`}
                  >
                    {lang.charAt(0).toUpperCase() + lang.slice(1)}
                  </button>
                ))}

                <button
                  onClick={() => copyToClipboard(codeExamples[selectedLang], selectedLang)}
                  className="ml-auto px-3 py-1.5 rounded-onyx text-sm text-gray-400 hover:text-white hover:bg-[#0b0c0d] transition-colors flex items-center gap-2"
                >
                  <AnimatePresence mode="wait">
                    {copiedCode === selectedLang ? (
                      <motion.span
                        key="copied"
                        initial={{ opacity: 0, scale: 0.9 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.9 }}
                        className="flex items-center gap-2"
                      >
                        <CheckIcon className="w-4 h-4 text-green-300" />
                        Copied!
                      </motion.span>
                    ) : (
                      <motion.span
                        key="copy"
                        initial={{ opacity: 0, scale: 0.9 }}
                        animate={{ opacity: 1, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.9 }}
                        className="flex items-center gap-2"
                      >
                        <ClipboardDocumentIcon className="w-4 h-4" />
                        Copy
                      </motion.span>
                    )}
                  </AnimatePresence>
                </button>
              </div>

              {/* Code Block */}
              <pre className="min-w-0 overflow-x-auto whitespace-pre-wrap break-words bg-[#0b0c0d] p-6 [overflow-wrap:anywhere]">
                <code className="text-sm text-gray-300 font-mono">
                  {codeExamples[selectedLang]}
                </code>
              </pre>
            </div>
          </div>
        </motion.section>

        {/* API Endpoints */}
        <motion.section
          id="api-endpoints"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.4 }}
          className="scroll-mt-24 py-12 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <h2 className="font-display text-2xl tracking-tight mb-6">API Endpoints</h2>

            <div className="rounded-panel bg-[#0e1011] border border-gray-800/80 overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-gray-800/70">
                    <th className="text-left py-3 px-4 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500 font-medium">
                      Method
                    </th>
                    <th className="text-left py-3 px-4 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500 font-medium">
                      Endpoint
                    </th>
                    <th className="text-left py-3 px-4 font-mono text-[10px] uppercase tracking-eyebrow text-gray-500 font-medium hidden md:table-cell">
                      Description
                    </th>
                  </tr>
                </thead>
                <motion.tbody
                  initial="hidden"
                  animate="visible"
                  variants={{
                    visible: { transition: { staggerChildren: 0.05 } },
                  }}
                >
                  {endpoints.map((ep, i) => (
                    <motion.tr
                      key={i}
                      variants={{
                        hidden: { opacity: 0, x: -10 },
                        visible: { opacity: 1, x: 0 },
                      }}
                      className="border-b border-gray-800/40 last:border-0 hover:bg-white/[0.015] transition-colors"
                    >
                      <td className="py-3 px-4 whitespace-nowrap">
                        <span
                          className={`px-2 py-1 rounded-onyx text-xs font-mono font-semibold ${
                            methodColors[ep.method]
                          }`}
                        >
                          {ep.method}
                        </span>
                      </td>
                      <td className="min-w-0 break-all px-4 py-3 font-mono text-xs text-gray-300 sm:text-sm">
                        {ep.path}
                      </td>
                      <td className="py-3 px-4 text-gray-400 text-sm hidden md:table-cell">
                        {ep.desc}
                      </td>
                    </motion.tr>
                  ))}
                </motion.tbody>
              </table>
            </div>

            <p className="mt-4 text-gray-500 text-sm">
              Base URL: <code className="text-gray-400">https://onyx.ajuna.website/api</code>.
              Endpoint paths in the table are relative to this base URL. The generated OpenAPI
              schema is served at <code className="text-gray-400">/openapi.json</code> when docs are
              enabled by the deployment operator; the public deployment disables them.
            </p>
          </div>
        </motion.section>

        {/* Automation */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.45 }}
          className="py-12 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <h2 className="font-display text-2xl tracking-tight mb-6">Automation and Local Use</h2>
            <div className="grid md:grid-cols-2 gap-4">
              {automation.map((item) => {
                const commands = item.intentId ? commandsFor(item.intentId, item.commandIds) : [];
                return (
                  <div
                    key={item.title}
                    id={item.id}
                    className={`scroll-mt-24 min-w-0 rounded-panel bg-[#0e1011] border border-gray-800/80 p-6 ${
                      item.id === "mcp" || item.id === "ci-gate-api" ? "md:col-span-2" : ""
                    }`}
                  >
                    <h3 className="font-display text-lg tracking-tight mb-2">{item.title}</h3>
                    <p className="text-gray-400 text-sm leading-relaxed">{item.description}</p>
                    {commands.length > 0 ? (
                      <div className="mt-4 grid gap-4 lg:grid-cols-2">
                        {commands.map((command) => (
                          <CodeBlock key={command.id} label={command.label} code={command.code} />
                        ))}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        </motion.section>

        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.48 }}
          className="py-12 border-b border-gray-800/60"
        >
          <div className="max-w-6xl mx-auto px-6">
            <h2 className="font-display text-2xl tracking-tight mb-2">Local Workflows</h2>
            <p className="text-gray-500 text-sm mb-6">
              Short copyable commands from the Field Manual, repeated here with stable anchors for
              deep links.
            </p>
            <div className="grid gap-6 lg:grid-cols-2">
              {localWorkflowBlocks.map((block) => {
                const intent = intentById[block.intentId];
                const commands = commandsFor(block.intentId, block.commandIds);
                return (
                  <div
                    key={block.id}
                    id={block.id}
                    className="scroll-mt-24 min-w-0 rounded-panel border border-gray-800/80 bg-[#0e1011] p-5"
                  >
                    <p className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                      {intent.label}
                    </p>
                    <h3 className="mt-2 font-display text-lg tracking-tight text-white">
                      {intent.title}
                    </h3>
                    <p className="mt-2 text-sm leading-relaxed text-gray-500">{intent.role}</p>
                    <div className="mt-4 space-y-3">
                      {block.id === "local-scan" && (
                        <>
                          <p className="text-sm leading-relaxed text-gray-400">
                            With Node.js and npm installed, run this once. Then scan from your
                            project folder. Use onyx scan --profile full for the full local scanner
                            profile; missing external tools are provisioned on demand, and scans
                            fail closed unless you intentionally pass --allow-incomplete. For source
                            installs or older setups, see the{" "}
                            <a
                              className="text-brass-300 underline"
                              href="https://github.com/Sagar4173/ONYX/blob/master/backend/README.md"
                            >
                              CLI installation guide
                            </a>
                            .
                          </p>
                          <CodeBlock label="Install ONYX CLI" code={CLI_INSTALL_COMMAND} />
                          <CodeBlock label="Check scanner setup" code="onyx doctor" />
                        </>
                      )}
                      {block.id === "pre-push-hook" && (
                        <p className="text-sm leading-relaxed text-gray-400">
                          Installs a fast pre-commit secret scan and a full pre-push gate scan by
                          default. Existing hooks are chained, not replaced, and restored on
                          uninstall. Use onyx hooks run pre-commit or onyx hooks run pre-push for
                          Husky, pre-commit, or lefthook. The hosted PR gate remains the server-side
                          backstop.
                        </p>
                      )}
                      {block.id === "local-fix" && (
                        <p className="text-sm leading-relaxed text-gray-400">
                          Run these from the backend/ directory of the ONYX checkout with its
                          virtual environment active after{" "}
                          <a
                            className="text-brass-300 underline"
                            href="https://github.com/Sagar4173/ONYX/blob/master/docs/INSTALLATION.md#local-development"
                          >
                            backend setup
                          </a>
                          . Local fix needs a configured AI provider; it is not included in npm or
                          pipx installs.
                        </p>
                      )}
                      {commands.map((command) => (
                        <CodeBlock key={command.id} label={command.label} code={command.code} />
                      ))}
                    </div>
                    {block.id === "self-host" ? (
                      <div className="mt-3 flex flex-wrap gap-x-4">
                        <a
                          href="https://github.com/Sagar4173/ONYX/blob/master/docs/INSTALLATION.md"
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex min-h-[44px] items-center text-xs text-brass-300 hover:underline"
                        >
                          Installation guide
                        </a>
                        <a
                          href="https://github.com/Sagar4173/ONYX/blob/master/deploy/oracle/README.md"
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex min-h-[44px] items-center text-xs text-brass-300 hover:underline"
                        >
                          Oracle deployment notes
                        </a>
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        </motion.section>

        {/* Help */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, delay: 0.5 }}
          className="py-12"
        >
          <div className="max-w-4xl mx-auto px-6 text-center">
            <h2 className="font-display text-2xl tracking-tight mb-4">Need Help?</h2>
            <p className="text-gray-400 mb-6">
              Can't find what you're looking for? Send a message or open an issue.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <a
                href="mailto:support@ajuna.website"
                className="px-6 py-3 rounded-onyx bg-brass-400 text-gray-950 font-semibold hover:bg-brass-300 transition-colors"
              >
                Contact Support
              </a>
              <a
                href="https://github.com/Sagar4173/ONYX/issues"
                target="_blank"
                rel="noopener noreferrer"
                className="px-6 py-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] text-gray-300 hover:text-white hover:border-gray-700 transition-colors"
              >
                Open an Issue
              </a>
            </div>
          </div>
        </motion.section>
      </main>

      {/* Footer */}
      <motion.footer
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.4, delay: 0.6 }}
        className="border-t border-gray-800/60 py-8"
      >
        <div className="max-w-6xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-4">
          <p className="text-gray-500 text-sm">
            © {new Date().getFullYear()} ONYX Security Intelligence
          </p>
          <div className="flex items-center gap-6 text-sm">
            <Link to="/documentation" className="text-brass-300">
              Documentation
            </Link>
            <Link to="/terms" className="text-gray-500 hover:text-gray-300 transition-colors">
              Terms
            </Link>
            <Link to="/legal" className="text-gray-500 hover:text-gray-300 transition-colors">
              Data Policy
            </Link>
          </div>
        </div>
      </motion.footer>
    </div>
  );
};

export default DocumentationPage;
