# Security Policy and Deployment Security

## Reporting a Vulnerability

Report security issues privately through
[GitHub Security Advisories](https://github.com/Sagar4173/ONYX/security/advisories/new).

Include:

- affected version or commit
- reproduction steps
- realistic impact
- any suggested remediation

Do not open a public issue for an undisclosed vulnerability. Do not include
live credentials, tokens, or customer data in a report.

ONYX does not currently operate a paid bug-bounty program. Security fixes are
applied to the `master` branch. There is no long-term support branch.

---

## Implemented Controls

### Authentication and sessions

- Passwords are hashed with bcrypt; plaintext passwords are never stored.
- Access and refresh tokens are JWTs signed with `SECRET_KEY`.
- Account lockout defaults to 5 failed attempts for 30 minutes.
- TOTP 2FA is available for password and SSO accounts.
- Google SSO verifies the ID token signature and audience and supports an
  optional email-domain allowlist.
- Session records support listing and revocation, including logout-all.
- API tokens are stored as SHA-256 hashes, have a visible prefix, and support
  expiration. Token values are returned only at creation. Expiration,
  active-user status, per-path read/write scopes, and exact/CIDR IP allowlists
  are enforced. Tokens are limited to data-plane endpoints; management,
  authentication, and token-administration routes accept JWT sessions only.
- WebSocket connections require a valid JWT.

### Authorization

- Role-based access: Admin, Security Manager, Developer, Viewer.
- Administrative routes require the admin role.
- Project and report routes check ownership or team membership.
- Enterprise compliance routes require a valid JWT; retention writes require
  admin, and audit query/export require a security-manager or admin role.
- Webhook scan status checks reject access to another user's scan.

### Data protection

- Sensitive fields are encrypted at rest with Fernet, using a key derived from
  `SECRET_KEY` through PBKDF2.
- URLs and logs are scrubbed to remove embedded credentials before they are
  exposed through APIs or logs.
- Audit records include a SHA-256 event hash and a verification endpoint.
  This is tamper-evident, not tamper-proof: an actor with database write access
  could recompute hashes.
- Webhook payloads are sanitized before storage, and only a limited set of
  non-secret headers is persisted.

### Application protections

- Request bodies are limited to 10 MB based on `Content-Length`.
- SlowAPI rate limits cover login, webhooks, AI, and other sensitive endpoints.
- CORS origins are explicit; production does not default to permissive origins.
- Webhook requests fail closed with HTTP 503 when `WEBHOOK_SECRET` is unset.
- Webhooks accept either `x-onyx-webhook-secret` / `x-webhook-secret` or a
  GitHub-style `x-hub-signature-256` HMAC-SHA256 signature.
- Global exception handling avoids returning raw internal errors.
- Notification email templates autoescape user and scanner values. Pre-built
  finding fragments escape each interpolated field and are marked safe only at
  the template boundary.
- Security headers and HTTPS termination must be provided by the deployed nginx
  or an upstream reverse proxy.

---

## Required Production Configuration

Set these in `backend/.env`:

```env
ENVIRONMENT=production
DEBUG=false
SECRET_KEY=<at-least-32-random-characters>
MONGODB_URI=<authenticated MongoDB connection string>
FRONTEND_URL=https://your-domain.example
CORS_ORIGINS=https://your-domain.example
WEBHOOK_SECRET=<random-webhook-secret>
```

Additional recommendations:

- Use a unique `SECRET_KEY` per environment. It signs JWTs and derives the
  field-encryption key. Changing it invalidates existing sessions and makes
  previously encrypted fields undecryptable unless they are migrated first.
- Configure `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or
  `OPENAI_API_KEY` if Ollama is not available.
- Configure `SENTRY_DSN` if error reporting is required.
- Behind the bundled nginx set `TRUST_PROXY_HEADERS=true` so rate limits and
  API-token IP allowlists use the real client address. nginx overwrites or
  appends `X-Forwarded-For`, and the backend reads the rightmost entry. Never
  enable this when uvicorn is directly reachable by clients.
- Set `AUTO_FIX_TOKEN` only when auto-fix push/PR automation is enabled. Use a
  least-privilege token and rotate it after suspected exposure.
- Configure SMTP for password reset and email verification.
- Configure `GOOGLE_CLIENT_ID` and, preferably, `GOOGLE_ALLOWED_DOMAINS` for SSO.
- After provisioning the first administrator, set `ALLOW_REGISTRATION=false`
  unless self-service signup is intended. The backend default is `true`.

Repository and deployment secrets must be supplied through the environment,
not committed to the repository.

---

## Deployment Checklist

### Network and TLS

- Oracle primary: publish no host ports. Cloudflare Tunnel is outbound-only, and
  Cloudflare terminates TLS at the edge. Allow only SSH in the Oracle security
  list/NSG, and restrict SSH to trusted source addresses.
- EC2 fallback or local: terminate HTTPS with a valid certificate and expose only
  ports 80/443 publicly.
- Never publish MongoDB (`27017`), the backend (`8000`), or Ollama (`11434`) to
  the internet.
- Add security headers at nginx or the upstream proxy, including HSTS after
  HTTPS is verified, `X-Content-Type-Options`, `Referrer-Policy`, and a suitable
  Content-Security-Policy.
- `deploy/oracle/backend.env.example` sets `ENABLE_DOCS=false`; keep `/docs`,
  `/openapi.json`, and `/metrics` private unless they are intentionally exposed.
- The tunnel token is a Compose file secret. It must be mode `0644` inside a
  mode `0700` `deploy/oracle/secrets/` directory because Compose bind-mounts the
  file and cloudflared runs as UID 65532. Do not widen the directory or commit
  the token.

### MongoDB

- Production uses MongoDB Atlas only; do not run a MongoDB container in the
  Oracle stack.
- Require TLS and the backend rejects `tlsInsecure`,
  `tlsAllowInvalidCertificates`, and `tlsAllowInvalidHostnames`.
- Restrict Atlas access with the network allowlist and use a dedicated database
  user limited to the ONYX database.
- Back up with `deploy/oracle/scripts/backup.sh` and restore-test regularly.
- Do not treat MongoDB as a secrets vault; rotate any credential previously
  stored in scan data or auto-fix URLs.

### AI providers and Ollama

- Prefer cloud AI credentials when the host has limited memory.
- Ollama needs roughly 8 GB or more for a 7B model and is the final fallback in
  the default `AI_PROVIDER_CHAIN`; it is used when reachable.
- Do not expose Ollama without authentication or a private network.
- Treat all model output as untrusted. Auto-fix changes require approval before
  they are applied or submitted.

### Webhooks and SCM

- Generate a strong `WEBHOOK_SECRET`. Production deployments inject it through
  the process environment, so rotate it in the host environment file
  (`backend.env` for Compose or the systemd `EnvironmentFile`), restart the
  backend, then update the SCM webhook. The admin rotation endpoint returns
  HTTP 409 in that mode and only writes `backend/.env` for dotenv-only local
  runs.
- Prefer least-privilege SCM tokens scoped to the required repositories.
- Review generated fix PRs before merging.
- Rotate tokens that were ever embedded in clone or push URLs.

### Frontend

- Build with the intended `VITE_API_URL` and `VITE_WS_URL`. The Docker/nginx
  default is same-origin `/api`, which avoids CORS and hostname drift.
- Do not deploy a development build that hardcodes `127.0.0.1`.
- Keep dependencies updated and review npm audit output.

---

## Dependency Audit

Run both audits before a release and after changing lockfiles:

```bash
cd frontend
npm audit --omit=dev

python -m pip_audit -r backend/requirements.txt
```

Status as of 2026-12-17:

- Frontend production and development dependencies report no known
  vulnerabilities (`npm audit` and `npm audit --omit=dev`). The dev toolchain
  was upgraded to Vite 6.4.6, Vitest 5.1.2, Storybook 11.0.7, and ESLint 9
  with flat config; dev-only packages are not shipped in the nginx image.
- The backend database stack was moved to Beanie 1.30 / Motor 3.7 /
  PyMongo 4.18.3+ to clear the PyMongo 4.8 advisories. `python-jose` was removed
  because it was unused and its algorithm-confusion guard remains bypassable in
  3.5.0; JWT handling uses PyJWT.
- `pip-audit -r backend/requirements.txt` still reports 40 `filelock` 3.x
  advisories because Safety 3.8.1 requires `filelock<4.0,>=3.16.1`. Safety's
  latest release and `main` branch keep that cap, and no fixed 3.x exists. The
  single high advisory (GHSA-v4x8-3wr5-3wq8) affects `ReadWriteLock`, which
  Safety does not use; Safety only imports `FileLock` for its cache file. All
  advisories require a local attacker able to plant symlinks or hardlinks beside
  lock files, while the backend image runs as a single non-root user that owns
  `/app`, and Safety is used only as a CLI scanner. Do not force `filelock` 4.x
  under Safety; revisit when Safety raises its cap.

### Static analysis

Run Bandit at high severity before a release:

```bash
backend/.venv/Scripts/bandit -r backend -q -lll \
  -x backend/tests,backend/.venv,backend/evals
```

As of 2026-12-08 that reports no high-severity issues. The remaining medium
findings were reviewed: wildcard binds and `/tmp` defaults are intentional in the
container, the flagged SQL strings interpolate only static condition clauses and
pass all values as bind parameters, and pickle is used only for model artifacts
the application itself wrote under `ML_MODELS_PATH`.

---

## Known Limitations

- No built-in secrets manager or automatic key rotation.
- `SECRET_KEY` rotation requires a migration plan for encrypted fields.
- Rate limits and scheduled-scan leases are process-local unless `REDIS_URL` is
  configured. Redis shares counters and coordination, but scan cancellation
  state remains local; run one worker until multi-worker cancellation is solved.
  The optional local/Oracle Redis service is unauthenticated on the private
  Compose network; do not expose it or reuse it for untrusted data.
- The root local/self-hosted Compose file includes an unauthenticated MongoDB
  container; the Oracle production stack does not use it and requires Atlas.
- ML training data and models are stored under the backend data volume
  (`data/ml_anomaly_detection.db` and `data/ml_models`). Protect that volume and
  include it in backups; `deploy/oracle/scripts/backup.sh` captures it.
- Oracle `deploy.sh`, `rollback.sh`, and the Jenkins fallback restore code and
  images only; none restores Atlas data or the backend volume. Oracle `deploy.sh`
  auto-rolls back after a post-start failure unless `ONYX_AUTO_ROLLBACK=0`.
  Back up the database and volume before deploys.
- The documented host setup runs Jenkins and the application as the same
  `ec2-user`. A compromise of either is a compromise of both; a separate
  Jenkins agent user is preferable for stronger isolation.
- The Jenkins pipeline downloads Trivy and Gitleaks release installers
  remotely. Pin versions and verify checksums or mirror the archives for
  reproducible, supply-chain-resistant builds. The backend Docker image pins
  GitLeaks, Trivy, SOPS, CodeQL, Lynis, Nuclei, Nuclei templates, and ZAP and
  verifies their published SHA-256 checksums before smoke-checking every
  bundled scanner as UID 10001. Checkov is installed from a pinned PyPI
  version in an isolated `/opt/checkov` virtualenv, and Semgrep is pinned in
  the backend image.
- Frontend publication replaces `/var/www/onyx` non-atomically, so a request
  during a deploy can see a mix of old and new assets.
- WebSocket tokens are sent in the query string. Access logging is suppressed,
  but nginx error logs can still record the URI on upstream errors.
- Setting `ALLOW_REGISTRATION=false` blocks backend registration and SSO
  auto-provisioning, but the current frontend can still display the signup UI.
- No formal certifications or compliance attestations are claimed by the
  project. Compliance features produce mappings and reports, not certification.
- Automated tests do not replace a live deployment, penetration test, or
  dependency and infrastructure review.

If you find a vulnerability or a mismatch between this document and the code,
report it privately and treat the code as authoritative until it is resolved.
