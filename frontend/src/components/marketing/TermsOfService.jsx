/**
 * Terms of Service Page - ONYX Security Platform
 * Terms for the hosted platform and self-hosted deployments
 */
import { motion } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import {
  DocumentTextIcon,
  ShieldCheckIcon,
  ScaleIcon,
  ExclamationTriangleIcon,
  CurrencyDollarIcon,
  XCircleIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import { OnyxLockup } from "../common";

const TermsOfService = () => {
  const navigate = useNavigate();
  const lastUpdated = "December 17, 2026";
  const effectiveDate = "December 17, 2026";

  const sections = [
    {
      id: "acceptance",
      title: "Acceptance of Terms",
      icon: CheckCircleIcon,
      content: `By accessing or using the ONYX Security Intelligence platform ("Service"), you agree to these Terms of Service ("Terms"). If you use the Service on behalf of an organization, you represent that you have the authority to bind that organization.

If you do not agree to these Terms, do not access or use the Service. We may update these Terms by posting a revised version with a new effective date; continued use after posting means you accept the updated Terms.`,
    },
    {
      id: "description",
      title: "Description of Service",
      icon: ShieldCheckIcon,
      content: `ONYX provides a security scanning and evidence platform. Depending on configuration and installed scanner binaries, it includes:

• **Security scanning**: SAST, secret detection, SCA, container, DAST, and IaC checks across 14 scanner integrations. Some scanners require external binaries on the host; /health reports what is available.
• **PR security gate**: gate-v1 checks changed files only, fails on new critical or high findings, and can emit SARIF 2.1.0. It runs from any CI caller, GitHub Actions, or the GitHub App.
• **Reports and SBOMs**: Scan reports in JSON, PDF, and CSV, and SBOM export in SPDX or CycloneDX.
• **AI-assisted guidance**: Optional analysis and remediation text from a configurable provider chain (default: Gemini, Groq, OpenRouter, and local Ollama; legacy OpenAI can also be configured). AI App Security checks are deterministic and do not call an LLM.
• **Local workflow**: A CLI and stdio MCP server for local scans, validated fixes, hooks, and agent integration. Test execution is CLI-only.
• **Secret response workflow**: Project-scoped human response records for detected secrets. The Service does not validate, rotate, or revoke credentials.
• **Compliance mapping**: Findings are mapped to controls from 10 frameworks and exported as reports. These mappings are not a certification and are not a substitute for an audit.
• **Integrations**: User-initiated Jira issue creation with SSRF-validated site URLs, and notifications by email, Slack, Teams, or WebSocket.

The Service is provided "as is" and features may change.`,
    },
    {
      id: "accounts",
      title: "User Accounts",
      icon: DocumentTextIcon,
      content: `**Registration**: Provide accurate information and verify your email address. You are responsible for maintaining the confidentiality of your credentials.

**Account Security**: Notify us promptly of any unauthorized access. You are responsible for activity that occurs under your account. TOTP two-factor authentication, Google SSO, session controls, and scoped API tokens are available.

**Account Types and Roles**: There are no paid plans, trials, or billing tiers. Role-based access includes Admin, Security Manager, Developer, and Viewer.

**Deletion**: There is no self-service account deletion screen. Administrators can delete user accounts, and you may contact support@ajuna.website to request deletion.

**Eligibility**: You must have the legal capacity to enter into these Terms and be at least 18 years old, or the age of majority in your jurisdiction.`,
    },
    {
      id: "acceptable-use",
      title: "Acceptable Use",
      icon: ScaleIcon,
      content: `You agree NOT to use the Service to:

• **Scan Without Authorization**: Scan repositories or test targets you do not own or have permission to test. DAST scanners must only be pointed at allowlisted targets you are authorized to test.
• **Malicious Activity**: Develop malware, exploit vulnerabilities, launch attacks, or conduct denial-of-service activity.
• **Abuse**: Overwhelm systems, evade rate limits, or bypass authentication or authorization.
• **Unauthorized Access**: Access other users' accounts, projects, tokens, or data.
• **Interference**: Reverse engineer, decompile, or extract source code except as permitted by applicable law or the repository's license.
• **Resale or Service Abuse**: Resell or sublicense access to the hosted Service without authorization.
• **Illegal or Harmful Content**: Upload code or content intended to damage systems or violate law.

Violations may result in suspension or termination of access.`,
    },
    {
      id: "intellectual-property",
      title: "Intellectual Property",
      icon: DocumentTextIcon,
      content: `**Our Property**: ONYX, its logos, and the platform's original features and documentation are owned by ONYX Security Intelligence and protected by applicable law.

**Your Content**: You retain rights to your source code and data. You grant the deployment operator a limited license to process your code and data solely to provide the Service, including sending finding metadata and short code excerpts to configured AI providers as described in the Privacy Policy.

**Feedback**: You grant a right to use feedback you provide without obligation, provided it does not contain confidential information.

**Model Training**: ONYX does not run its own model-training pipeline on your code. Configured AI providers process prompts under their own terms; review those terms before enabling them.`,
    },
    {
      id: "fees",
      title: "Fees",
      icon: CurrencyDollarIcon,
      content: `**No Paid Plans**: The hosted deployment currently has no paid plans, trials, checkout, or billing, and ONYX does not charge fees for the Service.

**Self-Hosted Costs**: If you self-host ONYX, you are responsible for your own infrastructure, database, provider, and network costs, and for complying with the licenses of the components you deploy.

**Future Offerings**: Any future paid offering would be stated separately and would not apply retroactively.`,
    },
    {
      id: "data-handling",
      title: "Data Handling",
      icon: ShieldCheckIcon,
      content: `**Processing**: Repository content is cloned into temporary working directories for scanning. Findings, reports, audit events, and secret response records are stored in the deployment's MongoDB database.

**Third-Party Processing**: When AI or integration features are configured, finding metadata and short code excerpts, or integration content, may be sent to the providers described in the Privacy Policy. Data is not guaranteed to remain on ONYX infrastructure.

**Retention**: Default retention windows and configurable retention policies are described in the Data Protection Policy. Deletion is performed by administrators or through retention policies.

**Location**: ONYX does not offer a contractual data-residency guarantee. Self-hosted deployments control their own locations.

**Privacy**: Data handling is governed by our Privacy Policy and Data Protection Policy, which are incorporated into these Terms.`,
    },
    {
      id: "disclaimers",
      title: "Disclaimers",
      icon: ExclamationTriangleIcon,
      content: `**As-Is Basis**: The Service is provided "AS IS" and "AS AVAILABLE" without warranties of any kind, express or implied.

**No Guarantee**: We do not guarantee that:
• The Service will detect all vulnerabilities
• Every scanner will be available (optional binaries may be missing)
• AI-generated content will be accurate
• Compliance mappings will satisfy any audit or certification
• The Service will be uninterrupted or error-free
• The Service will meet your specific requirements

**Security Limitations**: Automated scanning is one component of a security program. You remain responsible for your security posture, for evaluating findings, and for verifying fixes and credentials.

**Third-Party Tools and Providers**: Scanner binaries, AI providers, Jira, Slack, Teams, and other third-party components are governed by their own terms. We are not responsible for their availability or output.`,
    },
    {
      id: "liability",
      title: "Limitation of Liability",
      icon: ScaleIcon,
      content: `**No-Fee Basis**: Because the hosted Service is offered without charge, and to the fullest extent permitted by law, ONYX and the operators of a self-hosted deployment are not liable for indirect, incidental, special, consequential, or exemplary damages, or for loss of profits, data, goodwill, or business opportunities arising from use of or inability to use the Service.

**Scope**: This includes damages from vulnerabilities that were not detected or not remediated, from reliance on AI-generated guidance, from credential or secret exposure, or from third-party providers.

**Exceptions**: Nothing in these Terms limits liability that cannot be limited or excluded under applicable law.`,
    },
    {
      id: "termination",
      title: "Termination",
      icon: XCircleIcon,
      content: `**By You**: You may stop using the Service at any time and request account deletion through support. There is no self-service deletion screen.

**By Us**: The deployment operator may suspend or terminate access if you violate these Terms, create risk or legal exposure, or abuse the Service.

**Effect of Termination**: Access is revoked and data is handled according to the retention and deletion provisions in the Privacy Policy and Data Protection Policy, unless retention is required by law. Provisions that by their nature should survive termination continue to apply.`,
    },
    {
      id: "general",
      title: "General Provisions",
      icon: DocumentTextIcon,
      content: `**Updates**: We may update these Terms by posting a revised version with a new effective date.

**Entire Agreement**: These Terms, together with the Privacy Policy and Data Protection Policy, constitute the entire agreement regarding the hosted Service.

**Severability**: If any provision is found unenforceable, the remaining provisions continue in effect.

**No Waiver**: Failure to enforce a provision is not a waiver of that provision.

**Assignment**: You may not assign these Terms without consent. The operator may assign them in connection with a merger, acquisition, or reorganization.

**Contact**: For questions about these Terms, contact legal@ajuna.website.`,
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
              <ScaleIcon className="w-4 h-4 text-brass-300" />
              <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
                Legal
              </span>
            </div>
            <h1 className="font-display text-4xl md:text-5xl leading-[1.05] tracking-tight mb-4">
              Terms of Service
            </h1>
            <p className="text-gray-400">
              Effective: {effectiveDate} | Last updated: {lastUpdated}
            </p>
          </div>

          {/* Important Notice */}
          <motion.div
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.3, delay: 0.1 }}
            className="bg-amber-500/10 border border-amber-500/20 rounded-panel p-6 mb-12"
          >
            <div className="flex items-start gap-4">
              <ExclamationTriangleIcon className="w-6 h-6 text-amber-400 flex-shrink-0 mt-0.5" />
              <div>
                <h3 className="font-semibold text-amber-400 mb-2">Important Notice</h3>
                <p className="text-gray-400 text-sm">
                  Please read these Terms carefully before using ONYX. By using the Service, you
                  acknowledge that you have read, understood, and agree to be bound by these Terms.
                  If you do not agree, please do not use the Service.
                </p>
              </div>
            </div>
          </motion.div>

          {/* Table of Contents */}
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: 0.15 }}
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
              visible: { transition: { staggerChildren: 0.06 } },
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
            <h3 className="font-display text-xl tracking-tight mb-2">Questions About Terms?</h3>
            <p className="text-gray-400 mb-6">
              Contact our legal team for any questions about these Terms of Service.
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
            <Link to="/terms" className="text-brass-300">
              Terms of Service
            </Link>
            <Link to="/privacy" className="text-gray-500 hover:text-gray-300 transition-colors">
              Privacy Policy
            </Link>
          </div>
        </div>
      </motion.footer>
    </div>
  );
};

export default TermsOfService;
