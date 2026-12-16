/**
 * Privacy Policy Page - ONYX Security Platform
 * Describes the actual data handling of the public deployment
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

const PrivacyPolicy = () => {
  const navigate = useNavigate();
  const lastUpdated = "December 17, 2026";

  const sections = [
    {
      id: "introduction",
      title: "Introduction",
      icon: DocumentTextIcon,
      content: `ONYX Security Intelligence ("ONYX," "we," "us," or "our") operates the public ONYX deployment at onyx.ajuna.website and maintains the publicly available platform that can also be self-hosted. This Privacy Policy explains what the platform processes, how it is used, and the choices available to you.

By accessing or using ONYX, you acknowledge this Privacy Policy. If you do not agree, do not use the platform.`,
    },
    {
      id: "data-collection",
      title: "Information We Collect",
      icon: ServerIcon,
      content: `We process information you provide or that is created when you use the platform:

• **Account Information**: Name, email address, and a bcrypt password hash. Optional TOTP secrets for two-factor authentication and Google SSO identifiers when you enable those sign-in methods.
• **Repository Data**: Repository URLs, branch names, scan and exclude paths, and optional access tokens for private repositories. Repositories are cloned to temporary working directories for scanning.
• **Scan Results**: Findings, severities, file paths, line context, code snippets attached to findings, risk and security scores, remediation suggestions, reports, SBOMs, and compliance mapping output.
• **Secret Response Records**: Human-entered status, evidence notes, references, and ownership for detected secrets. ONYX does not submit, validate, rotate, or revoke credentials.
• **API Tokens and Sessions**: API tokens are stored as a SHA-256 hash with a visible prefix, scopes, optional expiration, and optional IP allowlist. Sessions are stored so you can review and revoke them.
• **Notification and Integration Settings**: Email and in-app notification preferences. Deployment operators configure Slack and Teams webhook URLs through environment variables. If you initiate a Jira connection, the site configuration, email, and an encrypted Jira API token are stored for your account.
• **Audit and Usage Data**: Hash-verifiable audit events, scan metadata, IP addresses, browser information, and request logs used for security and operations.
• **Contact Form**: The public contact form delivers your name, email address, topic, and message to the support inbox by email. The application does not store the message content.`,
    },
    {
      id: "data-use",
      title: "How We Use Your Information",
      icon: EyeSlashIcon,
      content: `We use your information to:

• **Provide the Service**: Clone and scan repositories, run the PR gate, generate findings and reports, and maintain secret response records.
• **Authentication and Security**: Verify accounts, enforce role-based access, manage sessions and API tokens, detect abuse, and keep audit records.
• **AI-Assisted Guidance**: When an AI provider is configured, send finding metadata and short code excerpts to that provider to produce analysis or remediation guidance.
• **Notifications and Integrations**: Deliver alerts by email, Slack, Teams, or WebSocket, and create Jira issues only when a user explicitly requests it.
• **Operations and Improvement**: Monitor reliability, debug failures, and measure aggregate usage.

We do not sell personal data.`,
    },
    {
      id: "ai-processing",
      title: "AI Processing and Recipients",
      icon: ShieldCheckIcon,
      content: `AI features are optional and only run when a provider is configured. An auto-configured chain defaults to Gemini, Groq, OpenRouter, and Ollama in order; OpenAI remains available as an explicit or legacy fallback.

• **Analysis requests** include finding metadata such as scanner, rule ID, title, description (capped at 500 characters), severity, file path, and CWE/CVE/OWASP references for up to 50 findings, plus project context, severity counts, and a scanner summary.
• **Remediation requests** include title, description (capped at 500 characters), file path, CWE/CVE references, knowledge guidance (up to 3 chunks of 400 characters each), and a code snippet capped at 300 characters.
• **Local option**: Ollama can run locally on infrastructure you control. Other providers receive these payloads from the deployment and process them under their own terms.
• **Deterministic checks**: AI App Security checks and risk/security scores are computed in code and do not call an LLM.

Because finding metadata and short code excerpts are sent to the configured provider or providers, do not assume source code is never shared with a third party. Self-hosted deployments choose their own provider configuration.`,
    },
    {
      id: "data-security",
      title: "Data Security",
      icon: LockClosedIcon,
      content: `We apply safeguards in the application and deployment:

• **Passwords and sign-in**: Passwords are hashed with bcrypt. TOTP two-factor authentication and Google SSO with optional domain allowlists are available.
• **Access control**: Role-based access separates Admin, Security Manager, Developer, and Viewer capabilities. API tokens are hashed, scoped, and can be restricted by IP address or CIDR range.
• **Credential storage**: Stored Jira API tokens use Fernet field encryption derived from SECRET_KEY. Keep SECRET_KEY private and manage it through your own incident process.
• **Transport**: The public deployment serves HTTPS through a reverse proxy with HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, and Permissions-Policy headers.
• **Audit integrity**: Audit events can be hash-verified to help detect modification.
• **Observability**: Sentry and Prometheus integrations are optional and active only when configured. Redis is an optional shared-state backend.

No system is perfectly secure. ONYX is not SOC 2 certified, does not claim a formal penetration test, and does not provide 24/7 intrusion monitoring.`,
    },
    {
      id: "data-retention",
      title: "Data Retention",
      icon: ServerIcon,
      content: `Default retention windows in the platform include:

• **Scan results**: 365 days
• **Archived reports**: 730 days
• **Compliance reports**: 2,555 days
• **Audit logs**: 2,555 days
• **User sessions**: 90 days
• **Notifications**: 180 days
• **Temporary files**: 7 days

Enterprise retention-policy endpoints let administrators define or adjust policies in supported deployments; confirm the scheduled cleanup behavior for your installation. Repositories are cloned into temporary working directories for scanning, while findings, reports, and audit records are stored in MongoDB. Backups, if configured by the operator, may retain data until their retention period expires.

There is no self-service account deletion screen. An administrator can delete a user with DELETE /api/admin/users/{user_id}. You can also request deletion or export by contacting privacy@ajuna.website.`,
    },
    {
      id: "data-sharing",
      title: "Information Sharing and Infrastructure",
      icon: UserGroupIcon,
      content: `ONYX does not sell personal data. Information is shared only as needed to run the service:

• **Infrastructure**: The public deployment uses Oracle Cloud as its primary host with EC2 and Jenkins fallback assets, MongoDB Atlas for the database, and Cloudflare for DNS, CDN, and edge security.
• **AI Providers**: When configured, Gemini, Groq, OpenRouter, Ollama, or legacy OpenAI receive the payloads described above.
• **Notifications**: Email delivery and WebSocket connections deliver alerts; deployment operators may configure Slack or Teams webhooks.
• **Jira**: If you explicitly create a Jira issue, issue content and the configured site credentials are sent to your Jira instance. ONYX validates the Jira URL to reduce SSRF risk.
• **Contact Form**: Contact messages are delivered to the support inbox by email.
• **Legal**: We may disclose information when required by law, valid legal process, or to protect the rights, safety, and security of the service and its users.
• **Business changes**: Information may transfer as part of a merger, acquisition, or asset sale.`,
    },
    {
      id: "your-rights",
      title: "Your Choices and Rights",
      icon: ShieldCheckIcon,
      content: `Depending on your jurisdiction, you may have rights to access, correct, delete, export, or object to processing of your personal data, and to withdraw consent where processing relies on it.

• **Account and session controls**: Review active sessions, revoke sessions, manage TOTP 2FA, and sign out of all sessions.
• **API tokens**: Create and revoke scoped API tokens through the API.
• **Notifications**: Update email and in-app notification preferences.
• **Requests**: Contact privacy@ajuna.website for access, correction, export, or deletion requests. Administrators can delete accounts; we may need to verify your identity before acting.

We handle requests as required by applicable law. This policy does not claim certification under GDPR, CCPA, or any other privacy framework.`,
    },
    {
      id: "international",
      title: "International Processing",
      icon: GlobeAltIcon,
      content: `The public deployment and its providers may process data in countries other than your own, including the locations of Oracle Cloud, MongoDB Atlas, Cloudflare, and any AI or notification providers you configure. ONYX does not offer a contractual data-residency guarantee.

Where required, the operator of a deployment is responsible for putting appropriate transfer safeguards in place. Self-hosted deployments control their own infrastructure and provider choices.`,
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
              Privacy Policy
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
            <h3 className="font-display text-xl tracking-tight mb-2">Questions About Privacy?</h3>
            <p className="text-gray-400 mb-6">
              Contact our privacy team for any privacy-related inquiries.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <a
                href="mailto:privacy@ajuna.website"
                className="px-6 py-3 rounded-onyx bg-brass-400 text-gray-950 font-semibold hover:bg-brass-300 transition-colors"
              >
                Contact Privacy Team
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
            <Link to="/privacy" className="text-brass-300">
              Privacy Policy
            </Link>
          </div>
        </div>
      </motion.footer>
    </div>
  );
};

export default PrivacyPolicy;
