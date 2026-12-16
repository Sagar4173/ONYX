/**
 * Data Policy Page - ONYX Security Platform
 * Describes data handling, retention, and processing for the platform
 */
import { motion } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import {
  ShieldCheckIcon,
  LockClosedIcon,
  EyeSlashIcon,
  ServerIcon,
  GlobeAltIcon,
  UserGroupIcon,
  DocumentTextIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import { OnyxLockup } from "../common";

const DataPolicy = () => {
  const navigate = useNavigate();
  const lastUpdated = "December 17, 2026";

  const sections = [
    {
      id: "introduction",
      title: "Introduction",
      icon: DocumentTextIcon,
      content: `ONYX Security Intelligence ("ONYX," "we," "us," or "our") provides a security scanning and evidence platform. This Data Protection Policy summarizes what data the platform handles, where it goes, how long it is kept, and the controls available to you. It applies to the public deployment at onyx.ajuna.website; self-hosted deployments are operated by their own administrators.

By accessing or using ONYX, you acknowledge this Policy. If you do not agree, do not use the platform.`,
    },
    {
      id: "data-collection",
      title: "Data We Process",
      icon: ServerIcon,
      content: `The platform processes:

• **Account data**: Name, email address, bcrypt password hash, optional TOTP secret, and Google SSO identifier when enabled.
• **Repository configuration**: Repository URL, branch, scan and exclude paths, and an optional access token for private repositories. Repositories are cloned to temporary working directories for scanning.
• **Scan and report data**: Findings, severities, file paths, line context, code snippets attached to findings, scores, remediation guidance, reports, SBOMs, and compliance mapping output.
• **Secret response records**: Human-entered status, evidence notes, references, and owners for detected secrets. ONYX never validates, rotates, or revokes a credential.
• **Tokens and sessions**: API tokens stored as a SHA-256 hash with a visible prefix, scopes, optional expiry, and optional IP allowlist; stored sessions for review and revocation.
• **Integration data**: Jira site configuration, email, and encrypted API token when a user initiates a Jira connection. Slack and Teams webhook URLs are configured by deployment operators through environment variables.
• **Operational data**: Hash-verifiable audit events, scan metadata, IP addresses, browser information, and request logs.
• **Contact form**: Name, email address, topic, and message delivered to the support inbox by email; the application does not store the message content.`,
    },
    {
      id: "data-use",
      title: "How Data Is Used",
      icon: EyeSlashIcon,
      content: `Data is used to:

• Run repository scans, PR gate checks, and reports, and to keep secret response records.
• Authenticate users, enforce role-based access, manage sessions and API tokens, and maintain audit evidence.
• Send alerts by email, Slack, Teams, or WebSocket, and create Jira issues only on explicit user request.
• Provide optional AI-assisted analysis or remediation guidance when a provider is configured.
• Operate, secure, and troubleshoot the service.

We do not sell personal data.`,
    },
    {
      id: "ai-processing",
      title: "AI Processing",
      icon: ShieldCheckIcon,
      content: `AI features are optional. When enabled, an auto-configured chain defaults to Gemini, Groq, OpenRouter, and Ollama in order; OpenAI remains available as an explicit or legacy fallback.

• **Analysis requests** send finding metadata (scanner, rule ID, title, description up to 500 characters, severity, file path, and CWE/CVE/OWASP references) for up to 50 findings, plus project context, severity counts, and a scanner summary.
• **Remediation requests** send title, description up to 500 characters, file path, CWE/CVE references, knowledge guidance (up to 3 chunks of 400 characters each), and a code snippet capped at 300 characters.
• **Ollama** can run locally on infrastructure you control. Other providers process these payloads under their own terms.
• **Deterministic checks** such as AI App Security and risk/security scores are computed in code without an LLM call.

Finding metadata and short code excerpts are therefore sent to configured providers; source code is not guaranteed to stay on ONYX infrastructure.`,
    },
    {
      id: "data-security",
      title: "Security Measures",
      icon: LockClosedIcon,
      content: `The platform uses:

• **Passwords and sign-in**: bcrypt password hashing, TOTP two-factor authentication, and Google SSO with optional domain allowlists.
• **Access control**: Role-based permissions for Admin, Security Manager, Developer, and Viewer roles; hashed, scoped API tokens with optional IP/CIDR allowlists.
• **Credential storage**: Fernet field encryption derived from SECRET_KEY for stored Jira API tokens. Keep SECRET_KEY private and manage it through your incident process.
• **Transport**: HTTPS through a reverse proxy with HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, and Permissions-Policy headers on the public deployment.
• **Audit integrity**: Hash-verifiable audit events.
• **Optional observability**: Sentry and Prometheus when configured; Redis is an optional shared-state backend.

No system is perfectly secure. ONYX is not SOC 2 certified, has no claimed formal penetration test, and does not provide 24/7 intrusion monitoring.`,
    },
    {
      id: "data-retention",
      title: "Retention and Deletion",
      icon: ServerIcon,
      content: `Default retention windows include:

• **Scan results**: 365 days
• **Archived reports**: 730 days
• **Compliance reports**: 2,555 days
• **Audit logs**: 2,555 days
• **User sessions**: 90 days
• **Notifications**: 180 days
• **Temporary files**: 7 days

Enterprise retention-policy endpoints let administrators define or adjust policies in supported deployments; confirm scheduled cleanup behavior for your installation. Cloned repositories live in temporary working directories during scanning; findings, reports, and audit records are stored in MongoDB. Backups, if configured, may retain data until their retention period expires.

There is no self-service account deletion screen. Administrators can delete a user with DELETE /api/admin/users/{user_id}, and deletion or export requests can be sent to legal@ajuna.website.`,
    },
    {
      id: "data-sharing",
      title: "Recipients and Infrastructure",
      icon: UserGroupIcon,
      content: `Data is not sold. It is shared only as needed to provide the service:

• **Hosting and storage**: Oracle Cloud primary host with EC2 and Jenkins fallback assets, MongoDB Atlas database, and Cloudflare for DNS, CDN, and edge security on the public deployment.
• **AI providers**: Gemini, Groq, OpenRouter, Ollama, or legacy OpenAI when configured.
• **Notifications**: Email delivery and WebSocket; Slack or Teams webhooks when configured by the deployment operator.
• **Jira**: Issue content and site credentials are sent to your Jira instance only when you explicitly request issue creation; the Jira URL is validated to reduce SSRF risk.
• **Contact form**: Messages are delivered to the support inbox by email.
• **Legal**: Disclosure when required by law, valid legal process, or to protect the service, its users, and their safety.
• **Business changes**: Data may transfer in a merger, acquisition, or asset sale.`,
    },
    {
      id: "your-rights",
      title: "Your Controls and Requests",
      icon: ShieldCheckIcon,
      content: `Available controls include:

• Reviewing and revoking sessions, managing TOTP 2FA, and signing out of all sessions.
• Creating and revoking scoped API tokens through the API.
• Updating email and in-app notification preferences.
• Requesting access, correction, export, or deletion by contacting legal@ajuna.website. Administrators perform account deletion; identity verification may be required.

Requests are handled as required by applicable law. This Policy does not claim certification under GDPR, CCPA, or any other framework.`,
    },
    {
      id: "international",
      title: "International Processing",
      icon: GlobeAltIcon,
      content: `The public deployment and its providers may process data in countries other than your own, including the locations of Oracle Cloud, MongoDB Atlas, Cloudflare, and configured AI or notification providers. ONYX does not offer a contractual data-residency guarantee.

Where required, the deployment operator is responsible for appropriate transfer safeguards. Self-hosted deployments choose their own infrastructure and providers.`,
    },
  ];

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      {/* Header */}
      <header className="fixed top-0 left-0 right-0 z-50 border-b border-gray-800/70 bg-gray-950/95">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center justify-between">
          <Link to="/" className="group text-white">
            <OnyxLockup size={40} tagline={false} />
          </Link>
          <button
            onClick={() => navigate(-1)}
            className="flex items-center gap-2 text-gray-400 hover:text-white transition-colors"
          >
            <ArrowLeftIcon className="w-4 h-4" />
            <span>Back</span>
          </button>
        </div>
      </header>

      {/* Content */}
      <motion.main
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
        className="pt-24 pb-16"
      >
        <div className="max-w-4xl mx-auto px-6">
          {/* Title */}
          <div className="text-center mb-12">
            <div className="inline-flex items-center gap-2 px-4 py-2 rounded-onyx bg-brass-500/10 border border-brass-500/20 mb-6">
              <ShieldCheckIcon className="w-4 h-4 text-brass-300" />
              <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                Legal
              </span>
            </div>
            <h1 className="font-display text-4xl md:text-5xl leading-[1.05] tracking-tight mb-4">
              Data Protection Policy
            </h1>
            <p className="text-gray-400">Last updated: {lastUpdated}</p>
          </div>

          {/* Table of Contents */}
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: 0.1 }}
            className="bg-[#0e1011] border border-gray-800/80 rounded-panel p-6 mb-12"
          >
            <h2 className="font-display text-lg tracking-tight mb-4">Table of Contents</h2>
            <ul className="grid md:grid-cols-2 gap-2">
              {sections.map((section, i) => (
                <li key={section.id}>
                  <a
                    href={`#${section.id}`}
                    className="flex items-center gap-2 text-gray-400 hover:text-brass-300 transition-colors text-sm"
                  >
                    <span className="font-mono text-brass-400">{i + 1}.</span>
                    {section.title}
                  </a>
                </li>
              ))}
            </ul>
          </motion.div>

          {/* Sections */}
          <motion.div
            initial="hidden"
            animate="visible"
            variants={{
              visible: { transition: { staggerChildren: 0.08 } },
            }}
            className="space-y-12"
          >
            {sections.map((section, index) => (
              <motion.section
                key={section.id}
                variants={{
                  hidden: { opacity: 0, y: 15 },
                  visible: { opacity: 1, y: 0 },
                }}
                id={section.id}
                className="scroll-mt-24"
              >
                <div className="flex items-center gap-3 mb-4">
                  <div className="p-2 rounded-onyx border border-brass-500/20 bg-brass-500/[0.07]">
                    <section.icon className="w-5 h-5 text-brass-300" />
                  </div>
                  <h2 className="font-display text-2xl tracking-tight">
                    {index + 1}. {section.title}
                  </h2>
                </div>
                <div className="prose prose-invert prose-gray max-w-none">
                  {section.content.split("\n\n").map((paragraph, i) => (
                    <p
                      key={i}
                      className="text-gray-400 leading-relaxed mb-4 whitespace-pre-line"
                      dangerouslySetInnerHTML={{
                        __html: paragraph
                          .replace(/\*\*(.*?)\*\*/g, "<strong class='text-white'>$1</strong>")
                          .replace(/• /g, "<span class='text-brass-400'>•</span> "),
                      }}
                    />
                  ))}
                </div>
              </motion.section>
            ))}
          </motion.div>

          {/* Contact */}
          <motion.div
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4, delay: 0.3 }}
            className="mt-16 p-8 bg-[#0e1011] border border-gray-800/80 rounded-panel text-center"
          >
            <h3 className="font-display text-xl tracking-tight mb-2">
              Questions About Data Protection?
            </h3>
            <p className="text-gray-400 mb-6">
              Contact our legal team for any data-related inquiries.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <a
                href="mailto:legal@ajuna.website"
                className="px-6 py-3 rounded-onyx bg-brass-400 text-gray-950 font-semibold hover:bg-brass-300 transition-colors"
              >
                Contact Legal Team
              </a>
              <Link
                to="/"
                className="px-6 py-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] text-gray-300 hover:text-white hover:border-gray-700 transition-colors"
              >
                Back to Home
              </Link>
            </div>
          </motion.div>
        </div>
      </motion.main>

      {/* Simple Footer */}
      <motion.footer
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: 0.4, delay: 0.4 }}
        className="border-t border-gray-800/60 py-8"
      >
        <div className="max-w-5xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-4">
          <p className="text-gray-500 text-sm">
            © {new Date().getFullYear()} ONYX Security Intelligence
          </p>
          <div className="flex items-center gap-6 text-sm">
            <Link to="/terms" className="text-gray-500 hover:text-gray-300 transition-colors">
              Terms of Service
            </Link>
            <Link to="/legal" className="text-brass-300">
              Data Policy
            </Link>
          </div>
        </div>
      </motion.footer>
    </div>
  );
};

export default DataPolicy;
