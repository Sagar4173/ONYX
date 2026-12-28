# ONYX Team Guide

- **Updated:** 2026-11-28
- **Purpose:** Shared operating context for developers, security engineers, and
  deployment owners.

---

## Team Ownership

### Sagar Wavhal - Lead Developer

GitHub: [@Sagar4173](https://github.com/Sagar4173)

Primary ownership:

- backend architecture and API composition
- frontend application and integration
- AI providers, retrieval, agents, and triage
- MongoDB models and service boundaries
- security-sensitive application changes

Key files: `backend/app.py`, `backend/config.py`, `backend/routes/`,
`backend/services/ai/`, `frontend/src/App.jsx`, `frontend/src/services/api.js`.

### Piyush More - Security Expert

GitHub: [@MorePiyush55](https://github.com/MorePiyush55)

Primary ownership:

- scanner integrations and finding normalization
- compliance mappings and reporting
- security rules, baselines, and drift analysis
- threat intelligence and vulnerability assessment
- security review of scanner and AI workflows

Key files: `backend/services/scanning/`, `backend/services/compliance/`,
`backend/services/security/`, `backend/services/rules/`.

### Rushikesh Phalke - DevOps Engineer

GitHub: [@rushiphalke247](https://github.com/rushiphalke247)

Primary ownership:

- Oracle Cloud Compose/Cloudflare Tunnel deployment (primary) and MongoDB Atlas
- Jenkins/EC2 fallback deployment and rollback procedures
- Docker images, Compose, and nginx
- GitHub Actions CI
- host capacity, logs, backups, and monitoring
- environment configuration and secret handling

Key files: `Jenkinsfile`, `deploy/`, `deploy/oracle/`, `docker-compose.yml`,
`backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`,
`.github/workflows/ci.yml`.

---

## Current Runtime Shape

- Frontend: React 18 SPA built with Vite, served by nginx.
- Backend: FastAPI on Python 3.13, run by Uvicorn in Compose on Oracle or by
  systemd on EC2.
- Database: MongoDB Atlas (MongoDB 7+) as the only database; required.
- AI: Gemini → Groq → OpenRouter → Ollama by default when `AI_PROVIDER=auto`.
  OpenAI is legacy/explicit.
- Scanning: 14 integrations; external binaries are optional and degrade
  gracefully when absent.
- Primary deployment target: Oracle Cloud, Docker Compose, Cloudflare Tunnel,
  Atlas, optional `local-ai` Ollama profile.
- Fallback deployment: Jenkins + EC2 + systemd + nginx against the same Atlas
  cluster. Never run both deployments concurrently.

---

## Local Setup

```powershell
git clone https://github.com/Sagar4173/ONYX.git
cd ONYX\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e . --no-deps
Copy-Item .env.example .env
python main.py
```

In another terminal:

```powershell
cd ONYX\frontend
npm install
npm run dev
```

URLs: frontend `http://localhost:5173`, API `http://localhost:8000`, OpenAPI
`http://localhost:8000/docs`.

Set `SECRET_KEY` and `MONGODB_URI` before starting. Do not use the example
secret outside local development.

---

## Repository Map

```text
backend/
├── app.py                 # middleware, router composition, WebSocket
├── config.py              # settings and AI provider chain
├── database.py            # Beanie initialization
├── models/                # documents and schemas
├── routes/                # domain route packages
├── services/              # business logic
│   ├── ai/                # providers, RAG, agents, ML, enrichment
│   ├── scanning/          # orchestrator and scanner implementations
│   ├── compliance/
│   ├── notifications/
│   ├── infrastructure/    # encryption and monitoring
│   ├── scheduling/
│   ├── scm/
│   ├── auth/
│   ├── analytics/
│   ├── rules/
│   ├── security/
│   └── triage/
├── knowledge/             # RAG corpus sources
├── data/                  # runtime SQLite and generated artifacts
└── tests/                 # pytest suite

frontend/
├── src/components/
├── src/layouts/
├── src/pages/
├── src/services/api.js
├── src/styles/
├── e2e/                   # Playwright smoke tests
├── nginx.conf
└── Dockerfile
```

---

## Verification Commands

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q

cd ..\frontend
cmd /c "npm test -- --reporter=dot"
cmd /c "npm run lint"
cmd /c "npm run build"

cd ..
git diff --check
```

Current verified counts: 1974 backend tests, 482 frontend tests.

Before declaring a change complete:

1. Run targeted tests for the changed area.
2. Run the broader suite when the change crosses modules.
3. Check authentication/authorization on new routes.
4. Check external input, secrets, URLs, and error messages.
5. Update living docs and route inventories.
6. Record anything not verified.

---

## Git and Review Rules

- Default branch: `master`.
- Use focused branches: `feature/*`, `fix/*`, `docs/*`, `refactor/*`.
- Commit format: `type(scope): description`.
- Stage explicit paths; never stage `.env`, credentials, generated artifacts, or
  `.superpowers/` ledgers.
- Do not force-push shared branches.
- Do not merge with unresolved critical correctness or security findings.
- Deployment changes need rollback and verification steps.

---

## Operational Checks

### Health

On the Oracle deployment, no service publishes a host port. Use the smoke test
or exec into the backend:

```bash
cd /opt/onyx/ONYX
docker compose -f deploy/oracle/compose.yaml exec -T backend \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=10).read().decode())"
bash deploy/oracle/scripts/smoke-test.sh
```

For local development or the EC2/systemd fallback:

```bash
curl -fsS http://localhost:8000/health
curl -fsS http://localhost/health
curl -fsS http://localhost:11434/api/tags   # only for local Ollama
```

### Scanner availability

```bash
# Oracle:
docker compose -f deploy/oracle/compose.yaml exec -T backend \
  curl -fsS http://127.0.0.1:8000/api/scanners/health

# Local or EC2/systemd:
curl -fsS http://localhost:8000/api/scanners/health
```

`/api/scanners/health` and `/health` (`scanners`) report the same canonical
14-scanner inventory with enabled/disabled state, availability, and redacted
errors. Disabled optional scanners are reported honestly instead of failing the
application. The Docker image bundles Bandit, Safety, Detect-Secrets, Semgrep,
GitLeaks, Trivy, SOPS, Checkov, CodeQL, Lynis, Nuclei with templates, OWASP ZAP
with a headless Java runtime, and the built-in scanners; TARGETARCH-aware
builds pin the binaries with checksums and smoke-check them as the runtime
user. The Oracle production stack enables all 14; DAST scanners still need an
allowlisted target URL and Lynis needs host-audit opt-in.

### AI configuration

The backend logs the configured provider chain at startup. Confirm which
providers have usable keys and whether Ollama is reachable at
`AI_LOCAL_BASE_URL`.

### Logs

- Oracle Compose: `docker compose -f deploy/oracle/compose.yaml logs -f backend`
  (also `frontend`, `cloudflared`, or `ollama` with `--profile local-ai`)
- EC2 systemd: `journalctl -u onyx-backend`
- Host nginx (EC2 fallback): `/var/log/nginx/error.log`
- EC2 Ollama: `$HOME/ollama/ollama.log`

---

## Deployment Ownership

Before deploying:

- confirm database backup
- confirm `SECRET_KEY`, `MONGODB_URI`, `FRONTEND_URL`, `CORS_ORIGINS`, and
  `WEBHOOK_SECRET` are set
- confirm frontend production URL is not `127.0.0.1`
- confirm bundled scanner runtime checks and AI model availability
- run tests locally or in CI

After deploying:

- run `bash deploy/oracle/scripts/smoke-test.sh` (internal checks always run;
  public Cloudflare checks run once DNS and the tunnel are ready)
- verify login and one authenticated page
- verify a manual scan and webhook event in a non-production project
- verify WebSocket updates
- check backend, frontend, and cloudflared logs
- record the deployed commit

Use `deploy/oracle/README.md` for Oracle first-time setup, host verification,
DNS/TLS, backup/restore, and the operator handoff checklist. `deploy.sh`
automatically rolls back to the previous successful commit after a
post-start failure; `rollback.sh` is available for manual rollback. Rollback
restores code and images only, so keep an Atlas/volume backup before changing
production.

The EC2/Jenkins path remains a dormant fallback and is documented in
`deploy/README.md`. Only one deployment may run against the Atlas cluster at a
time. Verify either rollback path on its host after pipeline changes.

---

## Secrets and Data

- Never place secrets in code, docs, logs, or issue reports.
- Use least-privilege SCM tokens.
- Rotate `AUTO_FIX_TOKEN` after exposure or team changes.
- Rotate `WEBHOOK_SECRET` in the host environment file (`backend.env` for
  Compose or the systemd `EnvironmentFile`), restart the backend, then update
  the SCM webhook. The admin rotation endpoint returns HTTP 409 when the
  environment supplies the secret; it only writes `backend/.env` for
  dotenv-only local runs.
- Avoid changing `SECRET_KEY` without a migration plan: it signs JWTs and
  derives the field-encryption key.
- Treat AI output and fetched repository content as untrusted input.

---

## Documentation Responsibilities

- API routes: update `docs/API.md`.
- Feature status: update `docs/PROJECT_STATUS.md`.
- Deployment behavior: update `docs/DEPLOYMENT.md` and `SECURITY.md`.
- Architecture: update `docs/ARCHITECTURE.md` when data flow or components change.
- Dated plans under `docs/superpowers/` are historical records. Do not rewrite
  them; add a new dated note when superseded.
