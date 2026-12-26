# ONYX User Guide

ONYX combines multi-tool security scanning, AI-assisted analysis, and compliance
reporting in one self-hosted platform.

---

## Getting Started

### Sign in

Open the ONYX URL for your deployment and sign in with your email/username and
password. Accounts with 2FA enabled must provide the current authenticator code.
Google SSO may be available depending on deployment configuration.

### Dashboard

The dashboard summarizes:

- security score and severity distribution
- recent scans and findings
- project activity
- scanner availability
- trend indicators

### Main navigation

| Page | Purpose |
|---|---|
| Dashboard | Security overview and quick actions |
| Projects | Repositories, teams, and scan configuration |
| Reports | Completed scan reports and downloads |
| Compliance | Framework coverage, controls, risk, and trends |
| Analytics | Cross-project security metrics |
| Scheduled Scans | Recurring scan configuration and history |
| Secret History | Secrets detected across scans |
| Settings | Profile, notifications, sessions, and API tokens |
| Admin | Users, projects, reports, audit logs, retention, ML, webhook configuration |

Some pages are role-restricted. Admin-only pages are hidden or rejected when the
account lacks permission.

---

## Running Scans

### Manual scan

1. Create a project and choose a **scan mode**:
   - **Repository Scan** requires a repository and runs static analysis only.
   - **Live Application Scan** requires no repository; it runs Nuclei and OWASP
     ZAP against an authorized target URL or public IP.
   - **Full Security Assessment** combines repository analysis with the
     authorized target deployment (Nuclei/OWASP ZAP and optional Lynis host
     audit).
2. For Live or Full mode, enter the target URL and confirm that you own the
   target or have explicit permission to test it. Changing the target clears
   the confirmation.
3. Open the project and start the scan.
4. Watch progress in real time. Results appear in the report when complete.

Repository URLs must not contain embedded credentials. Use the configured SCM
access token instead. A scan can be stopped while it is running. DAST targets
must be public `http://` or `https://` URLs without credentials; loopback,
private, and internal hosts are rejected unless the server allowlist permits
them.

### Local CLI scan

Install the CLI once with Node.js and npm (`npm install -g onyx-security-cli`)
and run it from the project directory:

```bash
onyx doctor
onyx scan
onyx scan --profile full
onyx scan --mode live --target-url https://staging.example.com --authorize-target
onyx scan --mode full_assessment --target-url https://staging.example.com --authorize-target --host-audit
onyx scanners list
```

`onyx scan` uses the three explicit modes and the four-scanner `gate` profile
by default. `--mode repository` (or omitting `--mode` without a target) runs
static repository analysis and never contacts a live application.
`--mode live` requires no repository and runs only the DAST scanners (Nuclei
and OWASP ZAP) against `--target-url`. `--mode full_assessment` combines the
repository with the authorized deployment; `--host-audit` adds Lynis on
Linux/macOS. Both DAST modes require `--authorize-target` to confirm you own the
target or are authorized to test it, plus a credential-free `http://` or
`https://` target URL. `--profile full` runs all 14 local scanners; in
repository mode DAST and Lynis are reported as skipped with reasons, and in
live mode only DAST scanners run. `--scanners` selects a comma-separated subset.
No ONYX account or API token is needed. Missing tools selected for the run are automatically downloaded
from pinned upstream versions (release assets are SHA-256 verified) into
`~/.onyx/scanners/` (override with
`ONYX_SCANNER_CACHE`). Use `onyx scanners install --all` to pre-install them, or
`onyx scan --no-install` / `onyx fix --no-install` /
`ONYX_DISABLE_TOOL_INSTALL=1` to disable downloads; missing tools are never
faked and are reported as skipped with reasons. The MCP local scan and fix tools
also accept `auto_install: false`. Safety 3.x uses its cloud-backed `scan` when
`SAFETY_API_KEY` is set (dependency metadata is uploaded to Safety) and falls
back to local unauthenticated `check` otherwise. Local
scans temporarily quarantine repository scanner config files (such as
`.semgrepignore`, `.bandit`, `.checkov.yaml`, and Trivy config files) for the
duration of the scan and restore them afterwards; use a writable checkout and
avoid concurrent scans of the same tree. See the
[CLI guide](../backend/README.md).

### Webhook-triggered scans

Configure the repository provider to send push or merge-request events to:

```text
https://your-domain.example/api/webhook/
```

Set a `WEBHOOK_SECRET` in the backend and configure the same secret in the SCM
webhook. ONYX accepts the shared-secret header or a GitHub-style HMAC-SHA256
signature. If no secret is configured, ingestion fails closed with HTTP 503.

See [Webhook Setup](webhook-github-actions.md) for a GitHub Actions example.
Manual scan API calls use `POST /api/webhook/scan` with a user access token.

### Scheduled scans

Open **Scheduled Scans**:

1. Create a schedule.
2. Choose a project, branch, scan types, cron expression, and timezone.
3. Enable the schedule.
4. Use run-now to test it and history to inspect previous executions.

Schedules are stored in MongoDB and run through the backend scheduler. Each
backend worker reconciles its jobs with MongoDB every
`SCHEDULE_SYNC_INTERVAL_SECONDS` (default 60), so schedule edits made through one
worker take effect on the others without a restart. Run one backend worker
unless the deployment configures shared state, so each scheduled run executes
once.

---

## Reports and Findings

A scan report includes:

| Section | Content |
|---|---|
| Overview | Security score, severity counts, scan metadata |
| Findings | Filterable vulnerabilities with file/line and code context |
| AI Analysis | Explanation, impact, and remediation guidance |
| Compliance | Framework/control mappings and coverage |
| Chat | Scan-aware Q&A with citations |
| Compare | Changes between scans or branches |

Reports can be exported as PDF. SBOM exports are available in SPDX and
CycloneDX formats from the enterprise security views.

### Finding workflow

- Review severity, confidence, and code context.
- Add labels or suppressions when appropriate.
- Mark false positives with supporting context.
- Use triage scoring to prioritize business impact.
- Generate a fix preview when AI-assisted remediation is enabled.
- Approve an auto-fix before any branch or pull request is created.
- Create a Jira issue when a tracker connection is configured.

Auto-fix is not autonomous. Review generated code and the resulting PR/MR before
merging.

### Jira issues

Connect your own Jira account in **Settings → API & Integration → Jira**:

- Enter the Jira site URL, the account email, and an API token created at
  `id.atlassian.com`.
- Set optional default values for the project key and issue type.
- Save the connection, then use **Test connection** to verify it.

The API token is encrypted before storage and is never returned by the API.
The site must be a public HTTPS URL; private, loopback, link-local, reserved,
and IPv4-embedded IPv6 targets are rejected. Leaving the token blank keeps the
stored token, but changing the Jira site requires entering the token again.
Changing the site, email, or token clears the verification status until you
test the connection again.

On a finding detail page, the Jira card shows the connection state. Choose the
project key and issue type, then select **Create Jira issue**. The created key
links to Jira. Creating an issue is always a user action: scans, triage, and
auto-fix never file tickets. Repeating the request returns the existing link
instead of creating a duplicate. Disconnecting the account from the same
settings card also removes your stored issue links.

### Secret history

Secret History tracks detected secrets per project:

- detection state (`active`, `resolved`, `dismissed`), updated automatically by
  scans
- response state (`Needs review`, `Confirmed real`, `Rotated / revoked`,
  `False positive`, `Accepted risk`), recorded by a human
- where and how often each secret was seen, plus discovery and resolution trends

Select a project, then open a finding with **Review**. The detail view shows
curated, revoke-first rotation guidance for the provider and the response
timeline. Guidance is static; ONYX does not test whether the credential is
still live.

Admins, security managers, and the project owner can record a response. Other
project members can view the history and timeline. A response can include:

- an evidence note describing what was verified and where the credential was
  revoked (never paste the secret value itself)
- an optional HTTPS reference to a provider audit or rotation record; ONYX
  never fetches it
- the person or team responsible for follow-up

A note is required when you mark a secret rotated, false positive, or accepted
risk. Repeating the current state requires new evidence. Every change appends a
timeline event, and updates are written to the audit log.

Rotating a credential does not remove the detected string from the repository.
If scans still find it, remove it from source and history or mark the response
appropriately. Rotate any exposed credential even if an earlier scan marked the
finding resolved.

---

## AI Assistant and Triage

### AI Chat

Ask scan-aware questions such as:

- "What is the highest-risk issue in this scan?"
- "How do I fix the SQL injection in login.py?"
- "Which findings affect PCI-DSS access-control controls?"
- "Show the evidence for this finding."

Answers may include citations from the local knowledge corpus. AI output can be
wrong or incomplete; verify it against the code and the finding evidence.

### Intelligent Triage

Triage combines severity, exploitability, CVSS, business context, trend, and age
into a priority score. Add business context to improve prioritization. The score
is decision support, not a replacement for security judgment.

### AI provider behavior

When `AI_PROVIDER=auto`, ONYX tries configured providers in the order:

```text
Gemini -> Groq -> OpenRouter -> Ollama
```

Unconfigured providers are skipped. OpenAI remains available when explicitly
configured or included in the chain for chat and other gateway surfaces, but
the fix and investigate agents only select free/local lanes (`groq`,
`openrouter`, or `ollama`) and never call paid OpenAI. If all providers fail,
AI features may be unavailable while scanning and reporting continue.

---

## Scanners

### Core integrations

Semgrep, Bandit, Safety, GitLeaks, Detect-Secrets, SOPS, Dependency
Governance, and AI App Security. The AI App Security scanner is built into the
backend and needs no binary.

### Optional integrations

Trivy, OWASP ZAP, Nuclei, CodeQL, Checkov, and Lynis are bundled in the
backend Docker image at pinned versions. They are enabled with environment
flags:

```env
ENABLE_TRIVY=true
ENABLE_ZAP=true
ENABLE_NUCLEI=true
ENABLE_CODEQL=true
ENABLE_CHECKOV=true
ENABLE_LYNIS=true
```

The Oracle production stack enables all 14 scanners. Missing optional tools
produce a degraded scan, not a failed application. Scanner health is available
from `/health` (`scanners`) and `GET /api/scanners/health`. Both report the
canonical 14-scanner inventory with enabled/disabled state, availability, and
redacted errors. At scan time, OWASP ZAP and Nuclei require an explicitly
allowlisted credential-free target URL, and Lynis requires host-audit opt-in.
The Docker image bundles Bandit, Safety, Detect-Secrets, Semgrep, GitLeaks,
Trivy, SOPS, Checkov, CodeQL, Lynis, Nuclei with templates, and OWASP ZAP with
a headless Java runtime; optional integration flags remain opt-in outside the
Oracle stack.

The local CLI uses the same 14 scanner integrations. Its default `gate` profile
runs Semgrep, Bandit, GitLeaks, and detect-secrets; `onyx scan --profile full`
adds the remaining local scanners. Missing tools selected for a run are
automatically downloaded from pinned upstream versions (release assets are
SHA-256 verified) into `~/.onyx/scanners/` (`ONYX_SCANNER_CACHE` overrides the
cache root). `onyx
scanners list` and `onyx scanners install --all` manage these tools, while
`--no-install` or `ONYX_DISABLE_TOOL_INSTALL=1` disables automatic downloads and
leaves missing tools skipped with reasons; `onyx fix --no-install` and the MCP
`auto_install` flag provide the same opt-out for those entry points. `onyx
doctor` shows gate and full-profile coverage for the current installation. DAST
scanners accept only an explicit credential-free `--target-url`; Nuclei defaults
to a bounded set of 21 low-request HTTP templates with rate, timeout, and
exclusion limits. Lynis host auditing is Linux/macOS only. Safety 3.x uses its
cloud-backed `scan` when `SAFETY_API_KEY` is set and the local unauthenticated
`check` fallback otherwise.

---

## Compliance

ONYX maps findings to compliance frameworks and identifiers, including commonly
used standards and custom framework IDs. Views include:

- framework coverage and control status
- risk summaries and trends
- project assessments
- compliance reports

Compliance features help organize evidence and remediation work. They do not
constitute certification or legal advice.

---

## Notifications

Configure supported integrations in Settings or deployment configuration:

- in-app WebSocket notifications
- Slack
- Microsoft Teams
- SMTP email

Notification failures do not block a completed scan, but repeated delivery
failures should be investigated in the backend logs.

---

## Account and API Access

### Sessions

View and revoke active sessions, or sign out of all sessions. Revoke unknown
sessions immediately and change the password.

### API tokens

Create API tokens for automation. The token value is shown only once.
Use it as a bearer token:

```http
Authorization: Bearer <token>
```

Set an expiration when creating a token and revoke unused tokens. Choose only
the scopes the integration needs, and add an exact-IP or CIDR allowlist when the
caller has stable egress addresses. Tokens can call data-plane endpoints such as
reports, scans, projects, analytics, stats, compliance, and enterprise-security
reads; management, authentication, and token-administration routes require a
normal sign-in. A token still acts as its owner within those allowed endpoints,
so treat it as a sensitive credential.

### Notifications and profile

Update display name, avatar, organization, department, and notification
preferences in Settings. Changing email or password requires the current
credentials.

---

## Troubleshooting

| Problem | Check |
|---|---|
| Cannot sign in | Credentials, account status, lockout, 2FA code, SSO configuration |
| Scan will not start | Repository URL, branch, SCM access, project access |
| Scan finds fewer results | Scanner binaries, optional scanner flags, scanner health |
| AI features unavailable | Provider keys, provider chain, Ollama availability |
| No webhook scans | URL `/api/webhook/`, secret/signature, SCM delivery logs |
| Schedule does not run | Backend scheduler, timezone, project access, backend worker count |
| Report missing | Scan status, backend logs, MongoDB connectivity |
| Charts or live updates stale | WebSocket connection and reverse-proxy upgrade headers |

For deployment failures, see [Deployment](DEPLOYMENT.md). For a suspected
vulnerability, follow [SECURITY.md](../SECURITY.md).
