# ONYX - Security Intelligence Platform

[![Python](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-18-blue.svg)](https://reactjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.139-green.svg)](https://fastapi.tiangolo.com/)
[![MongoDB](https://img.shields.io/badge/MongoDB-7.0+-green.svg)](https://www.mongodb.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Open-source, self-hosted security scanning and intelligence. ONYX combines
multi-tool scanning, AI-assisted triage and remediation, compliance reporting,
and enterprise controls in one platform.

---

## What ONYX Provides

### Security scanning

ONYX orchestrates 14 scanner integrations:

- **Python integrations:** Bandit, Safety, Detect-Secrets, Dependency
  Governance, and the built-in AI App Security scanner
- **Pinned scanner suite:** The backend image bundles and smoke-checks
  Semgrep `1.182.1`, GitLeaks `8.30.1`, Trivy `0.77.0`, SOPS `3.13.3`,
  Checkov `3.4.15` (isolated virtualenv), CodeQL `2.27.7`, Lynis `3.1.7`,
  Nuclei `3.11.1` with templates `v10.5.4`, and OWASP ZAP `2.17.1` with a
  headless Java 21 runtime. Release assets are pinned and checksum-verified
  where the upstream projects publish checksums.
- **Scan modes and opt-in safety controls:** Repository Scans run static
  analysis only. Live Application Scans require an authorized public web app
  URL or IP and no repository; Full Security Assessments combine a repository
  with its authorized deployment. DAST modes require an explicit
  ownership/authorization attestation and honor the server allowlist. Lynis
  requires explicit host-audit opt-in. The Oracle production stack enables all
  14 scanners; other deployments can enable the five optional integrations with
  `ENABLE_*=true`.

Bandit, Safety, and Detect-Secrets ship with the backend requirements; the AI
App Security and Dependency Governance scanners are pure Python and always
available. For backend source checkouts, install the external tools separately
on `PATH` (the Docker image already includes them). The standalone CLI instead
provisions pinned copies into a per-user cache on first use, verifying SHA-256
digests for release assets. Both `GET /health`
(`scanners`) and `GET /api/scanners/health` report the canonical 14-scanner
inventory with enabled/disabled state, availability, and redacted errors.

### AI analysis

- Vulnerability explanations, severity/risk assessment, and remediation guidance
- Retrieval-augmented chat with citations from the local knowledge corpus
- Prompt-injection screening before AI analysis
- Investigation and triage workflows
- Approval-gated auto-fix generation and pull/merge request creation, including
  deterministic Python dependency-upgrade PRs for pinned `requirements.txt`
  packages
- Optional IsolationForest anomaly detection for unusual scan results

`AI_PROVIDER=auto` follows `AI_PROVIDER_CHAIN` from left to right. The default
chain is **Gemini → Groq → OpenRouter → Ollama**, with OpenAI available as a
legacy gateway provider (the fix and investigate agents exclude paid OpenAI
and only use free/local lanes). Ollama is the final fallback and is used when
it is reachable; it is not required in production.

### Automation and reporting

- Scheduled scans with run history
- GitHub, GitLab, and Bitbucket push/merge-request webhooks
- Real-time WebSocket notifications plus Slack, Teams, and email integrations
- Per-user Jira issue creation from findings with encrypted API tokens and
  SSRF-safe requests; tickets are created only when a user asks
- SBOM generation in SPDX and CycloneDX formats
- PDF reports, scan trends, branch comparisons, and remediation tracking
- Compliance mappings, control status, risk summaries, and trends across major
  frameworks plus custom identifiers
- Secret-history tracking across scans

### Enterprise controls

- Role-based access control: Admin, Security Manager, Developer, Viewer
- JWT access/refresh tokens, session management, API tokens, and TOTP 2FA
- Google SSO with an optional email-domain allowlist
- Audit logging with integrity verification
- Retention policies and configurable data cleanup
- Sentry error tracking and Prometheus metrics
- Admin dashboard and user/project administration

---

## Technology

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 6, Tailwind CSS, TanStack Query |
| Backend | FastAPI, Python 3.13, Pydantic |
| Database | MongoDB 7+ with Beanie |
| AI | Google Gemini, Groq, OpenRouter, OpenAI, Ollama |
| Monitoring | Sentry, Prometheus |
| Shared state | Optional Redis 7 (rate limits, scheduler leases, WebSocket fan-out) |
| Deployment | Oracle Cloud with Docker Compose and Cloudflare Tunnel; EC2/Jenkins fallback |

MongoDB is required. Redis is optional: set `REDIS_URL` when running more than
one backend worker so rate-limit counters, scheduled-scan leases, and WebSocket
notifications are shared. Optional ML state lives under the backend data volume
(`data/ml_anomaly_detection.db` and `data/ml_models`) so it survives container
recreation and is included in the Oracle backup script.

---

## Quick Start

Just want to scan a project? [Install the ONYX CLI](backend/README.md) once
and run `onyx scan` from your project directory. The CLI is terminal-only; the
website remains the only graphical interface. The default `gate` profile runs
the four gate scanners and fails closed when a selected scanner is unavailable
(pass `--allow-incomplete` for an explicit partial-coverage result);
`onyx scan --profile full` adds the other local scanners and automatically
downloads pinned tools on first use (verifying SHA-256 digests for release
assets) unless they are already available. Local scans support versioned JSON,
SARIF 2.1.0 output, `.onyx.yaml` project defaults, and TTY-only per-scanner
progress.
`--mode repository` (default) runs static analysis only; `--mode live` scans
only an authorized `--target-url` with Nuclei/ZAP and needs no repository;
`--mode full_assessment` combines the repository with the authorized
deployment. DAST modes require `--authorize-target` to confirm ownership or
permission to test the target. `onyx scanners list` shows cache status,
and `onyx scan --no-install` disables downloads and reports missing tools as
skipped with reasons.

For pull-request checks, run `onyx gate` with `ONYX_API_URL` and
`ONYX_API_TOKEN` (see [CI Gate](docs/CI_GATE.md)); `onyx mcp` starts the stdio
MCP server. Local fixing (`onyx fix`) requires the backend source checkout and
its setup (including `pip install -e . --no-deps` below). From the `backend/`
directory with its virtual environment active, run `onyx fix` for a dry run of
the highest-priority finding, `--apply` to write and re-scan, or
`--apply --tests` to also run repository tests.

### Prerequisites

- Python 3.13+
- Node.js 22+
- MongoDB 7+ (local, Atlas, or Docker)
- Redis 7+ (optional; required only for multiple backend workers)
- Git

### Backend

```powershell
git clone https://github.com/Sagar4173/ONYX.git
cd ONYX\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e . --no-deps
Copy-Item .env.example .env
```

Set at least `SECRET_KEY` and `MONGODB_URI` in `backend/.env`. Generate a key
with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Start the API:

```powershell
python main.py
```

### Frontend

```powershell
cd ..\frontend
npm install
npm run dev
```

In development, the frontend connects directly to
`http://127.0.0.1:8000/api`; `VITE_API_URL` is used by production builds. Create
`frontend/.env` from `.env.example` only when a production build needs a
non-default API or WebSocket URL.

- Frontend: http://localhost:5173
- API: http://localhost:8000
- OpenAPI UI: http://localhost:8000/docs

Detailed setup: [Installation Guide](docs/INSTALLATION.md).

---

## Docker Compose (Local Development)

```powershell
Copy-Item backend\.env.example backend\.env
# Edit backend/.env: SECRET_KEY, FRONTEND_URL, and optional AI keys
docker compose up -d
docker compose exec ollama ollama pull qwen2.5-coder:7b
```

The frontend is published on port 80. The backend, MongoDB, and Ollama are only
reachable on the Compose network; nginx proxies same-origin `/api`, `/ws`,
`/health`, `/docs`, and `/openapi.json` requests. The backend image bundles
Bandit, Safety, Detect-Secrets, Semgrep, GitLeaks, Trivy, SOPS, Checkov,
CodeQL, Lynis, Nuclei (with templates), and OWASP ZAP (with a headless Java
runtime) plus the built-in scanners. The five optional integrations stay
disabled by default outside the Oracle stack; enable them with
`ENABLE_ZAP=true`, `ENABLE_NUCLEI=true`, `ENABLE_CODEQL=true`,
`ENABLE_CHECKOV=true`, and `ENABLE_LYNIS=true` in `backend/.env`. If
`AI_PROVIDER=auto` and no cloud AI key is configured, pull the Ollama model
before relying on local AI.

This local stack includes a MongoDB container and is not the production shape.
Production runs on Oracle Cloud with MongoDB Atlas and Cloudflare Tunnel; see
[deploy/oracle/README.md](deploy/oracle/README.md).

The backend image runs as UID 10001. If an existing `backend_data` volume was
created by an older root-running image, fix its ownership once (or remove the
volume to start fresh):

```powershell
docker compose run --rm --user root backend chown -R 10001:10001 /app/data
```

---

## Google SSO

Create an OAuth 2.0 **Web application** client ID in the
[Google Cloud Console](https://console.cloud.google.com/apis/credentials), then
configure the backend:

```env
GOOGLE_CLIENT_ID=1234567890-abc.apps.googleusercontent.com
GOOGLE_ALLOWED_DOMAINS=yourcompany.com
```

Setting `GOOGLE_CLIENT_ID` enables the **Sign in with Google** button. SSO users
are auto-provisioned as Viewers when registration is enabled and still pass
through 2FA, suspension, and email-verification checks.

---

## Testing

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q

cd ..\frontend
cmd /c "npm test -- --reporter=dot"
cmd /c "npm run lint"
cmd /c "npm run build"
```

Current verified counts: **2724 backend tests passed (16 skipped)** and
**769 frontend tests passed**.

---

## Project Structure

```text
ONYX/
├── backend/
│   ├── app.py                 # FastAPI entry point and router composition
│   ├── config.py              # Pydantic settings
│   ├── database.py            # MongoDB and Beanie initialization
│   ├── models/                # Documents and request/response schemas
│   ├── routes/                # API route packages
│   ├── services/
│   │   ├── ai/                # Providers, RAG, agents, ML, enrichment
│   │   ├── scanning/          # Scanner orchestration and implementations
│   │   ├── compliance/        # Compliance mappings and reporting
│   │   ├── notifications/     # WebSocket, Slack, Teams, email
│   │   ├── auth/              # JWT, sessions, 2FA
│   │   ├── scheduling/        # Scheduled scans
│   │   ├── scm/               # Git operations and auto-fix PRs
│   │   └── infrastructure/    # Encryption and monitoring
│   ├── knowledge/             # RAG corpus sources and ingestion notes
│   └── Dockerfile
├── frontend/
│   ├── src/
│   ├── e2e/
│   ├── Dockerfile
│   └── nginx.conf
├── Jenkinsfile                # Fallback EC2 deployment pipeline
├── deploy/
│   ├── oracle/                # Primary Oracle Cloud deployment
│   └── scripts/               # Fallback EC2 host config and bootstrap
├── docker-compose.yml         # Local development stack
├── .github/workflows/ci.yml
└── docs/
```

---

## Documentation

| Document | Description |
|---|---|
| [Installation](docs/INSTALLATION.md) | Local development and Docker setup |
| [API Reference](docs/API.md) | Authentication, conventions, and route inventory |
| [Architecture](docs/ARCHITECTURE.md) | Components, data flow, and design |
| [Deployment](docs/DEPLOYMENT.md) | Oracle production, EC2 fallback, and local Docker |
| [Oracle Runbook](deploy/oracle/README.md) | Primary Oracle Cloud setup and operations |
| [EC2 Runbook](deploy/README.md) | Dormant EC2/Jenkins fallback procedures |
| [User Guide](docs/USER_GUIDE.md) | End-user workflows and features |
| [Security](SECURITY.md) | Security model and deployment checklist |
| [Contributing](docs/CONTRIBUTING.md) | Development workflow and verification |
| [Team Guide](docs/TEAM_GUIDE.md) | Ownership, runtime context, and operations |
| [Roadmap](docs/ROADMAP.md) | Current priorities and known issues |
| [Project Status](docs/PROJECT_STATUS.md) | Implemented capabilities and known gaps |

---

## Team

| Role | Name | GitHub |
|---|---|---|
| Lead Developer | Sagar Wavhal | [@Sagar4173](https://github.com/Sagar4173) |
| Security Expert | Piyush More | [@MorePiyush55](https://github.com/MorePiyush55) |
| DevOps Engineer | Rushikesh Phalke | [@rushiphalke247](https://github.com/rushiphalke247) |

---

## Security

Report vulnerabilities privately through
[GitHub Security Advisories](https://github.com/Sagar4173/ONYX/security/advisories/new).
Do not open a public issue for an undisclosed vulnerability.

---

## License

MIT License — see [LICENSE](LICENSE).
