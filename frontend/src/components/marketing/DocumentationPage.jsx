/**
 * Documentation Page - ONYX Security Platform
 * Interactive API documentation and user guides
 */
import { motion, AnimatePresence } from "framer-motion";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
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

const DocumentationPage = () => {
  const navigate = useNavigate();
  const [copiedCode, setCopiedCode] = useState(null);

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
        { title: "Quick Start Guide", desc: "Get up and running in 5 minutes" },
        { title: "Account Setup", desc: "Configure your account and team" },
        { title: "First Scan", desc: "Run your first security scan" },
        { title: "Understanding Results", desc: "Interpret scan findings" },
      ],
    },
    {
      title: "Security Scanners",
      icon: ShieldCheckIcon,
      items: [
        { title: "SAST Scanning", desc: "Static application security testing" },
        { title: "Secret Detection", desc: "Find exposed credentials" },
        { title: "Container Security", desc: "Docker and container scanning" },
        { title: "IaC Analysis", desc: "Infrastructure as Code security" },
      ],
    },
    {
      title: "Integrations",
      icon: PuzzlePieceIcon,
      items: [
        { title: "GitHub Integration", desc: "Connect your GitHub repos" },
        { title: "GitLab Integration", desc: "Connect your GitLab projects" },
        { title: "CI/CD Pipelines", desc: "Integrate with your workflow" },
        { title: "Webhooks", desc: "Real-time notifications" },
      ],
    },
    {
      title: "API Reference",
      icon: CodeBracketIcon,
      items: [
        { title: "Authentication", desc: "Bearer access tokens" },
        { title: "Projects API", desc: "Manage projects" },
        { title: "Scans API", desc: "Trigger and manage scans" },
        { title: "Reports API", desc: "Generate reports" },
      ],
    },
  ];

  const codeExamples = {
    curl: `curl -X POST "https://onyx.ajuna.website/api/advanced-scanning/scan/comprehensive" \\
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "repository_url": "https://github.com/your-org/your-repo"
  }'`,
    python: `import requests

ACCESS_TOKEN = "your_access_token"
BASE_URL = "https://onyx.ajuna.website/api"

response = requests.post(
    f"{BASE_URL}/advanced-scanning/scan/comprehensive",
    headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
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
      'Authorization': 'Bearer YOUR_ACCESS_TOKEN',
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
    { method: "GET", path: "/projects", desc: "List all projects" },
    { method: "POST", path: "/projects", desc: "Create a new project" },
    {
      method: "GET",
      path: "/reports/{report_id}",
      desc: "Get a detailed scan report",
    },
    {
      method: "GET",
      path: "/reports/{report_id}/download",
      desc: "Download a report (PDF, HTML, or JSON)",
    },
  ];

  const methodColors = {
    GET: "text-green-300 bg-green-500/10 border border-green-500/20",
    POST: "text-brass-300 bg-brass-500/10 border border-brass-500/20",
    PUT: "text-orange-300 bg-orange-500/10 border border-orange-500/20",
    DELETE: "text-red-300 bg-red-500/10 border border-red-500/20",
  };

  return (
    <div className="min-h-screen bg-gray-950 text-white">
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
                Everything you need to integrate ONYX into your security workflow. Explore guides,
                API references, and best practices.
              </p>
            </div>
            <div className="flex gap-3">
              <Link
                to="/register"
                className="px-5 py-2.5 rounded-onyx bg-brass-400 text-gray-950 font-medium hover:bg-brass-300 transition-colors"
              >
                Get API Key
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
                className="p-6 rounded-panel bg-[#0e1011] border border-gray-800/80 hover:border-gray-700/70 transition-colors group cursor-pointer"
              >
                <cat.icon className="w-8 h-8 text-brass-300 mb-4 group-hover:scale-110 transition-transform" />
                <h3 className="font-display text-lg tracking-tight mb-3">{cat.title}</h3>
                <ul className="space-y-2">
                  {cat.items.map((item, j) => (
                    <li key={j} className="text-sm">
                      <span className="text-gray-300 hover:text-white cursor-pointer">
                        {item.title}
                      </span>
                      <span className="text-gray-600 ml-1">— {item.desc}</span>
                    </li>
                  ))}
                </ul>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </motion.section>

      {/* Quick Start */}
      <motion.section
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, delay: 0.2 }}
        className="py-12 border-b border-gray-800/60"
      >
        <div className="max-w-6xl mx-auto px-6">
          <h2 className="font-display text-2xl tracking-tight mb-6">Quick Start</h2>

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
                Sign up for a free account to get your API key.
              </p>
              <Link
                to="/register"
                className="text-brass-300 text-sm hover:underline flex items-center gap-1"
              >
                Sign Up <ArrowRightIcon className="w-3 h-3" />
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
              <h3 className="font-display text-lg tracking-tight mb-2">Get API Key</h3>
              <p className="text-gray-400 text-sm mb-3">
                Generate an API key from your dashboard settings.
              </p>
              <span className="text-bronze-200 text-sm flex items-center gap-1">
                <KeyIcon className="w-3 h-3" /> Settings → API Keys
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
                Use the API or dashboard to scan your repositories.
              </p>
              <span className="text-green-300 text-sm flex items-center gap-1">
                <CheckIcon className="w-3 h-3" /> Ready to go!
              </span>
            </motion.div>
          </motion.div>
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
            <div className="flex items-center gap-1 px-4 pt-4 border-b border-gray-800/70 pb-2">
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
            <pre className="p-6 overflow-x-auto bg-[#0b0c0d]">
              <code className="text-sm text-gray-300 font-mono">{codeExamples[selectedLang]}</code>
            </pre>
          </div>
        </div>
      </motion.section>

      {/* API Endpoints */}
      <motion.section
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, delay: 0.4 }}
        className="py-12 border-b border-gray-800/60"
      >
        <div className="max-w-6xl mx-auto px-6">
          <h2 className="font-display text-2xl tracking-tight mb-6">API Endpoints</h2>

          <div className="rounded-panel bg-[#0e1011] border border-gray-800/80 overflow-hidden">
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
                    className="border-b border-gray-800/40 last:border-0 hover:bg-white/[0.015] transition-colors cursor-pointer"
                  >
                    <td className="py-3 px-4">
                      <span
                        className={`px-2 py-1 rounded-onyx text-xs font-mono font-semibold ${
                          methodColors[ep.method]
                        }`}
                      >
                        {ep.method}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-sm text-gray-300">{ep.path}</td>
                    <td className="py-3 px-4 text-gray-400 text-sm hidden md:table-cell">
                      {ep.desc}
                    </td>
                  </motion.tr>
                ))}
              </motion.tbody>
            </table>
          </div>

          <p className="mt-4 text-gray-500 text-sm">
            Base URL: <code className="text-gray-400">https://onyx.ajuna.website/api</code>
          </p>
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
            Can't find what you're looking for? Our team is here to help.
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
            <Link to="/docs" className="text-brass-300">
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
