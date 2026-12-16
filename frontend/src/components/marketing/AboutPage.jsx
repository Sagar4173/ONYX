/**
 * About Page - ONYX Security Platform
 * Product scope, architecture, and honest limits
 */
import { motion } from "framer-motion";
import { Link, useNavigate } from "react-router-dom";
import {
  ShieldCheckIcon,
  SparklesIcon,
  UserGroupIcon,
  LightBulbIcon,
  HeartIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  CpuChipIcon,
  LockClosedIcon,
  BoltIcon,
} from "@heroicons/react/24/outline";
import { OnyxLogo, OnyxLockup } from "../common";
import { complianceFrameworks, scanners } from "./landingPageData";

const AboutPage = () => {
  const navigate = useNavigate();

  const values = [
    {
      icon: ShieldCheckIcon,
      title: "Evidence first",
      description:
        "Findings keep scanner, rule, location, and remediation context so a decision can be reviewed later.",
    },
    {
      icon: LightBulbIcon,
      title: "Honest limits",
      description:
        "Automated scanning is one part of a security program. We report what each scanner actually checked and never claim certification or automatic secret rotation.",
    },
    {
      icon: UserGroupIcon,
      title: "Developer workflow",
      description:
        "Changed-files-only PR checks, local fixes behind an explicit --apply, and a stdio MCP server for coding agents.",
    },
    {
      icon: HeartIcon,
      title: "Transparency",
      description:
        "Source, documentation, and known limitations are public. AI features use the provider chain you configure, including local Ollama.",
    },
  ];

  const stats = [
    { value: String(scanners.length), label: "Scanner integrations", icon: ShieldCheckIcon },
    {
      value: String(complianceFrameworks.length),
      label: "Framework mappings",
      icon: BoltIcon,
    },
    { value: "5", label: "AI providers, optional", icon: CpuChipIcon },
    { value: "Fernet", label: "Jira token encryption", icon: LockClosedIcon },
  ];

  const architecture = [
    {
      year: "API",
      title: "Application stack",
      description:
        "React and Tailwind frontend, FastAPI backend on Python 3.13, MongoDB Atlas through the Beanie ODM.",
    },
    {
      year: "AI",
      title: "Optional AI, with fallback",
      description:
        "Default order is Gemini, Groq, OpenRouter, then local Ollama; OpenAI remains available as an explicit or legacy fallback. AI App Security checks are deterministic and do not call an LLM.",
    },
    {
      year: "SCAN",
      title: "One finding model",
      description: `${scanners.length} scanner integrations share one finding schema. Scanners that need external binaries run when those binaries are installed; /health reports what is available.`,
    },
    {
      year: "GATE",
      title: "Pull-request gate",
      description:
        "gate-v1 scans changed files only, fails on new critical or high findings, and emits SARIF 2.1.0. The CLI and stdio MCP server cover local workflows.",
    },
    {
      year: "RESP",
      title: "Secret response",
      description:
        "Secret detections move through five human response states with evidence and audit events. ONYX never validates, rotates, or revokes a credential.",
    },
  ];

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      {/* Header */}
      <header className="fixed top-0 left-0 right-0 z-50 border-b border-gray-800/70 bg-gray-950/95">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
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

      {/* Hero Section */}
      <section className="relative pt-32 pb-20">
        <div className="max-w-4xl mx-auto px-6 text-center relative">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, ease: "easeOut" }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-onyx bg-brass-500/10 border border-brass-500/20 mb-8"
          >
            <SparklesIcon className="w-4 h-4 text-brass-300" />
            <span className="font-mono text-[10px] uppercase tracking-eyebrow text-brass-300">
              About ONYX
            </span>
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.15, ease: "easeOut" }}
            className="font-display text-4xl md:text-6xl leading-[1.05] tracking-tight mb-6"
          >
            Application security that <span className="text-brass-300">shows its work.</span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.3, ease: "easeOut" }}
            className="text-xl text-gray-400 max-w-2xl mx-auto leading-relaxed"
          >
            ONYX scans repositories, gates pull requests, and keeps a reviewable evidence trail. It
            runs hosted or self-hosted, with optional AI assistance and a local model option when
            you need one.
          </motion.p>
        </div>
      </section>

      {/* Mission Section */}
      <section className="py-20 border-t border-gray-800/60">
        <div className="max-w-6xl mx-auto px-6">
          <div className="grid md:grid-cols-2 gap-12 items-center">
            <div>
              <h2 className="font-display text-3xl md:text-4xl tracking-tight mb-6">Our Mission</h2>
              <p className="text-gray-400 text-lg leading-relaxed mb-6">
                Security work fails when findings are noisy, disconnected from the code, or
                impossible to prove later. ONYX brings scanners, pull-request checks, and
                remediation guidance into one consistent finding model so teams can act on the
                signal and keep the record.
              </p>
              <p className="text-gray-400 text-lg leading-relaxed mb-6">
                The stack is a React and Tailwind frontend, a FastAPI backend on Python 3.13,
                MongoDB Atlas through Beanie, and local retrieval with SQLite FTS5 and sqlite-vec.
                AI help comes from a configurable provider chain with graceful fallback; scanners
                that need external binaries run when those binaries are installed. Compliance output
                is mapping and reporting, not certification.
              </p>
              <div className="flex flex-wrap gap-4">
                <Link
                  to="/register"
                  className="px-6 py-3 rounded-onyx bg-brass-400 text-gray-950 font-semibold hover:bg-brass-300 transition-colors flex items-center gap-2"
                >
                  Create account
                  <ArrowRightIcon className="w-4 h-4" />
                </Link>
                <Link
                  to="/documentation"
                  className="px-6 py-3 rounded-onyx border border-gray-800 bg-[#0b0c0d] text-gray-300 hover:text-white hover:border-gray-700 transition-colors"
                >
                  Read the docs
                </Link>
              </div>
            </div>

            {/* Stats Grid */}
            <motion.div
              initial={{ opacity: 0, x: 30 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.6, delay: 0.4, ease: "easeOut" }}
              className="grid grid-cols-2 gap-4"
            >
              {stats.map((stat, i) => (
                <motion.div
                  key={i}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: 0.5 + i * 0.1, ease: "easeOut" }}
                  className="p-6 rounded-panel bg-[#0e1011] border border-gray-800/80 hover:border-brass-500/30 transition-colors group"
                >
                  <stat.icon className="w-8 h-8 text-brass-300 mb-4 group-hover:scale-110 transition-transform" />
                  <div className="font-display text-3xl leading-none text-white mb-1">
                    {stat.value}
                  </div>
                  <div className="font-mono text-[10px] uppercase tracking-eyebrow text-gray-500">
                    {stat.label}
                  </div>
                </motion.div>
              ))}
            </motion.div>
          </div>
        </div>
      </section>

      {/* Values Section */}
      <section className="py-20 bg-[#0b0c0d]">
        <div className="max-w-6xl mx-auto px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-60px" }}
            transition={{ duration: 0.5, ease: "easeOut" }}
            className="text-center mb-12"
          >
            <h2 className="font-display text-3xl md:text-4xl tracking-tight mb-4">Our Values</h2>
            <p className="text-gray-400 text-lg max-w-2xl mx-auto">
              The principles that guide the product
            </p>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-60px" }}
            transition={{ duration: 0.6, ease: "easeOut" }}
            className="grid md:grid-cols-2 lg:grid-cols-4 gap-6"
          >
            {values.map((value, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.4, delay: i * 0.1, ease: "easeOut" }}
                className="p-6 rounded-panel bg-[#0e1011] border border-gray-800/80 hover:border-gray-700/70 transition-colors group"
              >
                <div className="inline-flex p-3 rounded-onyx border border-brass-500/20 bg-brass-500/[0.07] mb-4 group-hover:scale-110 transition-transform">
                  <value.icon className="w-6 h-6 text-brass-300" />
                </div>
                <h3 className="font-display text-xl tracking-tight mb-2">{value.title}</h3>
                <p className="text-gray-400 text-sm leading-relaxed">{value.description}</p>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* Architecture Section */}
      <section className="py-20">
        <div className="max-w-4xl mx-auto px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-60px" }}
            transition={{ duration: 0.5, ease: "easeOut" }}
            className="text-center mb-12"
          >
            <h2 className="font-display text-3xl md:text-4xl tracking-tight mb-4">
              How ONYX is built
            </h2>
            <p className="text-gray-400 text-lg">Architecture and scope, without the mythology</p>
          </motion.div>

          <div className="relative">
            {/* Timeline line */}
            <div className="absolute left-8 top-0 bottom-0 w-px bg-gray-800 hidden md:block" />

            <div className="space-y-8">
              {architecture.map((item, i) => (
                <motion.div
                  key={item.year}
                  initial={{ opacity: 0, x: -20 }}
                  whileInView={{ opacity: 1, x: 0 }}
                  viewport={{ once: true }}
                  transition={{ duration: 0.4, delay: i * 0.15, ease: "easeOut" }}
                  className="flex gap-6 md:gap-8"
                >
                  {/* Label bubble */}
                  <div className="flex-shrink-0 w-16 h-16 rounded-onyx border border-brass-500/25 bg-brass-500/10 flex items-center justify-center text-brass-300 font-mono text-xs uppercase tracking-eyebrow">
                    {item.year}
                  </div>

                  {/* Content */}
                  <div className="flex-1 pt-2">
                    <h3 className="font-display text-xl tracking-tight mb-2">{item.title}</h3>
                    <p className="text-gray-400">{item.description}</p>
                  </div>
                </motion.div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <motion.section
        initial={{ opacity: 0, y: 30 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-80px" }}
        transition={{ duration: 0.6, ease: "easeOut" }}
        className="py-20"
      >
        <div className="max-w-4xl mx-auto px-6 text-center relative">
          <OnyxLogo className="w-16 h-16 mx-auto mb-6" />
          <h2 className="font-display text-3xl md:text-4xl tracking-tight mb-4">
            Ready to put ONYX to work?
          </h2>
          <p className="text-xl text-gray-400 mb-8 max-w-2xl mx-auto">
            Create an account on the public deployment, or run the same stack yourself with Docker.
            There are no paid plans or trials.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              to="/register"
              className="px-8 py-4 rounded-onyx bg-brass-400 text-gray-950 font-bold hover:bg-brass-300 transition-colors flex items-center gap-2"
            >
              Create account
              <ArrowRightIcon className="w-5 h-5" />
            </Link>
            <Link
              to="/documentation"
              className="px-8 py-4 rounded-onyx border border-gray-800 bg-[#0b0c0d] text-gray-300 hover:text-white hover:border-gray-700 transition-colors"
            >
              Read the docs
            </Link>
          </div>
        </div>
      </motion.section>

      {/* Footer */}
      <footer className="border-t border-gray-800/60 py-8">
        <div className="max-w-6xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-4">
          <p className="text-gray-500 text-sm">
            © {new Date().getFullYear()} ONYX Security Intelligence
          </p>
          <div className="flex items-center gap-6 text-sm">
            <Link to="/about" className="text-brass-300">
              About
            </Link>
            <Link to="/terms" className="text-gray-500 hover:text-gray-300 transition-colors">
              Terms
            </Link>
            <Link to="/legal" className="text-gray-500 hover:text-gray-300 transition-colors">
              Data Policy
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default AboutPage;
