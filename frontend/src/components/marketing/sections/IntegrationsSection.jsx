import { motion } from "framer-motion";

const integrations = [
  {
    name: "Repository URL",
    monogram: "GIT",
    category: "Scan source",
    desc: "Add a Git repository URL, branch, and optional access token for private repositories. There is no OAuth repository picker to configure.",
  },
  {
    name: "GitHub App",
    monogram: "GH",
    category: "PR gate",
    desc: "The App receives pull-request webhooks, resolves base and head server-side, and posts gate-v1 check runs. The flow is implemented but has not been live-verified in this deployment.",
  },
  {
    name: "Webhooks and CI",
    monogram: "CI",
    category: "Automation",
    desc: "Incoming GitHub, GitLab, and Bitbucket webhook payloads can trigger scans. GitHub Actions, the CLI, and the stdio MCP server cover pipeline and local runs.",
  },
];

const capabilities = [
  { name: "SARIF 2.1.0", desc: "Gate output" },
  { name: "REST API", desc: "Scoped tokens" },
  { name: "Slack / Teams", desc: "Notifications" },
  { name: "Jira", desc: "User-initiated" },
];

const IntegrationsSection = ({ id }) => (
  <motion.section
    initial={{ opacity: 0, y: 12 }}
    whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, margin: "-60px" }}
    transition={{ duration: 0.4 }}
    id={id || "integrations"}
    className="border-b border-gray-800/80 bg-[#0e1011] py-24"
  >
    <div className="mx-auto max-w-7xl px-6">
      <div className="mb-12 max-w-2xl">
        <p className="eyebrow mb-4 text-brass-400/90">Integrations</p>
        <h2 className="font-display text-4xl leading-[1.02] tracking-tight text-white md:text-5xl">
          Connect the repositories you already use.
        </h2>
        <p className="mt-4 text-sm leading-relaxed text-gray-400">
          Point ONYX at a repository URL, run a scan, and wire the same gate profile into your CI.
          No migration project or OAuth connection is required.
        </p>
      </div>

      <div className="grid gap-px overflow-hidden rounded-panel border border-gray-800/80 bg-gray-800/60 md:grid-cols-3">
        {integrations.map((item) => (
          <div
            key={item.name}
            className="group bg-[#0e1011] p-6 transition-colors hover:bg-[#121415]"
          >
            <div className="mb-6 flex h-11 w-11 items-center justify-center rounded-onyx border border-gray-700/70 bg-gray-900/60 font-mono text-[11px] tracking-[0.08em] text-brass-300 transition-colors group-hover:border-brass-500/30">
              {item.monogram}
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <h3 className="text-sm font-medium text-gray-100">{item.name}</h3>
              <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600">
                {item.category}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-gray-500">{item.desc}</p>
          </div>
        ))}
      </div>

      <div className="mt-8 flex flex-wrap items-center gap-2">
        <span className="mr-2 font-mono text-[9px] uppercase tracking-[0.12em] text-gray-600">
          Also available
        </span>
        {capabilities.map((cap) => (
          <div
            key={cap.name}
            className="flex items-baseline gap-2 rounded-onyx border border-gray-800/80 px-3 py-1.5"
          >
            <span className="text-[11px] font-medium text-gray-300">{cap.name}</span>
            <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-gray-600">
              {cap.desc}
            </span>
          </div>
        ))}
      </div>
    </div>
  </motion.section>
);

export default IntegrationsSection;
