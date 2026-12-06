/**
 * Data Policy Page - ONYX Security Platform
 * Professional data handling policy with real content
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
import { OnyxLogo } from "../common";

const DataPolicy = () => {
  const navigate = useNavigate();
  const lastUpdated = "December 26, 2025";

  const sections = [
    {
      id: "introduction",
      title: "Introduction",
      icon: DocumentTextIcon,
      content: `ONYX Security Intelligence ("ONYX," "we," "us," or "our") is committed to protecting your data. This Policy explains how we collect, use, disclose, and safeguard your information when you use our security scanning platform and related services.

By accessing or using ONYX, you agree to this Policy. If you do not agree with the terms of this Policy, please do not access the platform.`,
    },
    {
      id: "data-collection",
      title: "Information We Collect",
      icon: ServerIcon,
      content: `We collect information that you provide directly to us:

• **Account Information**: Email address, name, company name, and password when you register
• **Repository Data**: Source code, repository URLs, and configuration files you choose to scan
• **Scan Results**: Vulnerability findings, security scores, and remediation data
• **Usage Data**: How you interact with our platform, features used, and preferences
• **Communication Data**: Messages, feedback, and support requests

We automatically collect:
• **Device Information**: Browser type, operating system, IP address
• **Log Data**: Access times, pages viewed, referring URLs
• **Analytics**: Aggregated usage patterns and performance metrics`,
    },
    {
      id: "data-use",
      title: "How We Use Your Information",
      icon: EyeSlashIcon,
      content: `We use your information to:

• **Provide Services**: Perform security scans, generate reports, and deliver findings
• **Improve Platform**: Enhance scanning accuracy, develop new features, and optimize performance
• **Communication**: Send security alerts, product updates, and respond to inquiries
• **Security**: Detect, prevent, and address technical issues and abuse
• **Compliance**: Meet legal obligations and enforce our terms of service
• **Analytics**: Understand usage patterns to improve user experience

We never sell your personal data to third parties.`,
    },
    {
      id: "data-security",
      title: "Data Security",
      icon: LockClosedIcon,
      content: `We implement industry-standard security measures:

• **Encryption**: All data encrypted in transit (TLS 1.3) and at rest (AES-256)
• **Access Control**: Role-based access with multi-factor authentication
• **Infrastructure**: SOC 2 Type II certified data centers
• **Monitoring**: 24/7 security monitoring and intrusion detection
• **Auditing**: Regular security audits and penetration testing
• **Incident Response**: Documented incident response procedures

Your source code is processed in isolated, ephemeral environments and is not stored permanently after scanning unless you explicitly enable scan history.`,
    },
    {
      id: "data-retention",
      title: "Data Retention",
      icon: ServerIcon,
      content: `We retain your data as follows:

• **Account Data**: Retained while your account is active, deleted within 30 days of account deletion
• **Scan Results**: Retained for 90 days by default, configurable in your settings
• **Audit Logs**: Retained for 1 year for security and compliance purposes
• **Source Code**: Processed ephemerally, not permanently stored unless configured
• **Analytics Data**: Aggregated data retained for product improvement

You can request data deletion at any time through your account settings or by contacting support.`,
    },
    {
      id: "data-sharing",
      title: "Information Sharing",
      icon: UserGroupIcon,
      content: `We may share your information with:

• **Service Providers**: Cloud infrastructure, payment processors, and analytics services under strict data protection agreements
• **Legal Requirements**: When required by law, court order, or governmental authority
• **Business Transfers**: In connection with a merger, acquisition, or sale of assets
• **With Your Consent**: When you explicitly authorize sharing

We do NOT:
• Sell your personal information
• Share your source code with third parties
• Use your code to train AI models without consent
• Provide access to unauthorized parties`,
    },
    {
      id: "your-rights",
      title: "Your Rights",
      icon: ShieldCheckIcon,
      content: `Depending on your location, you may have the following rights:

• **Access**: Request a copy of your personal data
• **Correction**: Update or correct inaccurate information
• **Deletion**: Request deletion of your personal data
• **Portability**: Export your data in a machine-readable format
• **Objection**: Object to certain processing activities
• **Restriction**: Request limitation of processing
• **Withdrawal**: Withdraw consent where processing is based on consent

To exercise these rights, contact us at legal@onyx-security.io or through your account settings.`,
    },
    {
      id: "international",
      title: "International Transfers",
      icon: GlobeAltIcon,
      content: `ONYX operates globally and may transfer your data to countries other than your country of residence. We ensure appropriate safeguards are in place:

• **Standard Contractual Clauses**: EU-approved data transfer mechanisms
• **Compliance Frameworks**: Compliance with applicable frameworks
• **Data Processing Agreements**: Binding agreements with all processors
• **Adequacy Decisions**: Transfers to countries with adequate protection

We comply with GDPR, CCPA, and other applicable data regulations.`,
    },
  ];

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      {/* Header */}
      <header className="fixed top-0 left-0 right-0 z-50 border-b border-gray-800/70 bg-gray-950/95">
        <div className="max-w-5xl mx-auto px-6 py-4 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-3 group">
            <OnyxLogo className="w-8 h-8" />
            <span className="font-display text-xl tracking-tight text-brass-300">ONYX</span>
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
              Contact our Data Protection Officer for any data-related inquiries.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <a
                href="mailto:legal@onyx-security.io"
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
