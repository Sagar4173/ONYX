const MCP_CONFIG = `{
  "mcpServers": {
    "onyx": {
      "command": "onyx",
      "args": ["mcp"],
      "env": {
        "ONYX_API_URL": "https://onyx.ajuna.website",
        "ONYX_API_TOKEN": "<your ONYX API token>"
      }
    }
  }
}`;

const GATE_COMMAND = "onyx gate";

export const CLI_INSTALL_COMMAND = "npm install -g onyx-security-cli";

export const fieldManualIntents = [
  {
    id: "before-push",
    label: "Before I push",
    role: "Local scan, pre-commit, and pre-push hooks.",
    title: "Scan before you push.",
    description:
      "Install ONYX once, then run onyx scan from your project folder or add managed hooks. No ONYX account or API token needed.",
    prerequisites: [
      "Works on Windows, macOS, and Linux with Node.js and npm installed. No ONYX account or API token is required.",
    ],
    commands: [
      {
        id: "cli-install",
        label: "Install ONYX once",
        code: CLI_INSTALL_COMMAND,
        note: "Installs the onyx command for your platform. Run onyx scan from your project folder.",
      },
      {
        id: "scan",
        label: "Working tree scan",
        code: "onyx scan",
        note: "Runs the four-scanner gate profile. Use onyx scan --profile full for all local repository scanners; onyx doctor shows coverage.",
      },
      {
        id: "scan-staged",
        label: "Scan staged paths",
        code: "onyx scan --staged",
        note: "Scans the exact staged index contents; unstaged edits are ignored.",
      },
      {
        id: "hooks-install",
        label: "Install Git hooks",
        code: "onyx hooks install",
        note: "Installs a fast pre-commit secret scan and a full pre-push scan. Existing hooks are chained and restored on uninstall.",
      },
    ],
    outcome:
      "Exit 0 means the policy passed for the scanned scope, 1 means blocking findings, and 2 means a scan or input error. Run onyx doctor to check scanner setup.",
    docsHrefs: [
      { label: "Local scan setup", href: "/documentation#local-scan" },
      { label: "Pre-push hook reference", href: "/documentation#pre-push-hook" },
    ],
  },
  {
    id: "pull-request",
    label: "On every PR",
    role: "gate-v1 from CI or a GitHub App check.",
    title: "Gate every pull request.",
    description:
      "Run the changed-files gate from CI against exact base and head commits. GitHub App check runs provide the same gate without a workflow.",
    prerequisites: [
      "Set ONYX_API_URL and ONYX_API_TOKEN (write:gate). In GitHub Actions, onyx gate fills the repository and commit flags from the event; outside Actions pass --repository, --head-repository, --base-sha, and --head-sha. GitHub App check runs are the no-workflow alternative.",
    ],
    commands: [
      { id: "gate", label: "Run gate-v1", code: GATE_COMMAND },
      {
        id: "gate-sarif",
        label: "Run gate-v1 with SARIF",
        code: `${GATE_COMMAND} --sarif onyx.sarif`,
      },
    ],
    outcome: "Exit 0 passed, 1 failed, 2 scan, network, auth, or input error.",
    docsHrefs: [{ label: "PR gate reference", href: "/documentation#pr-gate" }],
  },
  {
    id: "ci-pipeline",
    label: "In my CI",
    role: "Call the gate API and download SARIF.",
    title: "Call the gate from any CI.",
    description:
      "Create a gate run from any CI with the API, then poll its result. Download SARIF 2.1.0 once the run is terminal.",
    prerequisites: [
      "Needs write:gate to create a run; reads accept read:gate or write:gate. Replace <base-sha> and <head-sha> with real commit SHAs.",
    ],
    commands: [
      {
        id: "create",
        label: "Create gate run",
        code: `curl -X POST "$ONYX_API_URL/api/ci/gate" \\
  -H "Authorization: Bearer $ONYX_API_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{
    "repository_url": "https://github.com/acme/app",
    "base_sha": "<base-sha>",
    "head_sha": "<head-sha>"
  }'`,
      },
      {
        id: "poll",
        label: "Read gate run",
        code: `curl "$ONYX_API_URL/api/ci/gate/$GATE_ID" \\
  -H "Authorization: Bearer $ONYX_API_TOKEN"`,
      },
      {
        id: "sarif",
        label: "Download SARIF 2.1.0",
        code: `curl "$ONYX_API_URL/api/ci/gate/$GATE_ID/sarif" \\
  -H "Authorization: Bearer $ONYX_API_TOKEN" \\
  -o onyx.sarif`,
      },
    ],
    outcome:
      "202 creates or resets a run; 200 reuses an existing run. Poll the gate_id; SARIF is application/sarif+json and returns 409 until the run is terminal.",
    docsHrefs: [{ label: "CI gate API reference", href: "/documentation#ci-gate-api" }],
  },
  {
    id: "local-fix",
    label: "Fix locally",
    role: "Propose, verify, then apply a local patch.",
    title: "Propose a fix. Prove it. Then write.",
    description:
      "Propose a local patch for the highest-priority finding, inspect the diff, then apply and verify it. ONYX re-scans the file and restores the original bytes if verification fails.",
    prerequisites: [
      "Runs from the backend/ directory of the ONYX checkout after backend setup (which adds the onyx command), with a configured AI provider (provider keys in backend/.env, or Ollama via AI_PROVIDER=ollama). Without flags, ONYX fixes the top current finding; pass --rule-id and --file to target a specific one.",
      "Dry run prints the diff; --apply writes atomically, re-scans, and restores the original bytes if verification fails. --tests requires --apply and runs repository tests without a shell. Dependency findings are not edited by local fix.",
    ],
    commands: [
      {
        id: "fix-dry",
        label: "Propose a fix",
        code: "onyx fix",
        note: "Fixes the highest-priority finding. Add --rule-id B101 --file app.py to target one.",
      },
      {
        id: "fix-apply",
        label: "Apply and re-scan",
        code: "onyx fix --apply",
      },
      {
        id: "fix-tests",
        label: "Apply with repository tests",
        code: "onyx fix --apply --tests",
      },
    ],
    outcome:
      "Exit 0 proposed/verified, 1 rejected and restored, 2 scan/config/selection/agent error. Batch: onyx fix --all --max-fixes 3 --apply.",
    docsHrefs: [{ label: "Local fix reference", href: "/documentation#local-fix" }],
  },
  {
    id: "mcp",
    label: "With an AI agent",
    role: "Expose ONYX tools over stdio MCP.",
    title: "Give your agent the evidence tools.",
    description:
      "Expose ONYX local scan and API tools to an MCP client over stdio. Store tokens in the MCP client's secret storage.",
    prerequisites: [
      "Install the CLI with npm, or use onyx mcp from the backend/ directory of the ONYX checkout after backend setup to include the local fix tool. API tools use ONYX_API_URL and ONYX_API_TOKEN; creating a gate needs write:gate, reading gate results accepts read:gate or write:gate. Test execution is intentionally not exposed over MCP.",
    ],
    commands: [
      { id: "mcp-start", label: "Start MCP server", code: "onyx mcp" },
      { id: "mcp-config", label: "MCP client configuration", code: MCP_CONFIG },
    ],
    outcome:
      "The server runs over stdio. Local fix is available from the backend checkout; test execution is intentionally not exposed.",
    docsHrefs: [{ label: "MCP reference", href: "/documentation#mcp" }],
  },
  {
    id: "self-host",
    label: "Self-host",
    role: "Run the whole stack with Docker Compose.",
    title: "Run the whole platform yourself.",
    description:
      "Run the same stack on your own infrastructure with Docker Compose. Edit backend/.env before starting the stack.",
    prerequisites: [
      "Docker with Compose. Edit backend/.env before starting (at least SECRET_KEY, MONGODB_URI, FRONTEND_URL); the Compose stack includes MongoDB, Redis, and Ollama services. Cloud AI keys can replace local Ollama. No paid tiers.",
    ],
    commands: [
      {
        id: "clone",
        label: "Clone repository",
        code: "git clone https://github.com/Sagar4173/ONYX.git",
      },
      { id: "cd", label: "Enter repository", code: "cd ONYX" },
      {
        id: "env",
        label: "Create backend environment file",
        code: "cp backend/.env.example backend/.env",
      },
      { id: "compose", label: "Start the stack", code: "docker compose up -d --build" },
    ],
    outcome:
      "Full details live in docs/INSTALLATION.md; hosted Oracle notes live in deploy/oracle/README.md.",
    docsHrefs: [{ label: "Self-host reference", href: "/documentation#self-host" }],
  },
];
