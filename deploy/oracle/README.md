# ONYX on Oracle Cloud

This is the primary production deployment for ONYX.

```text
Internet
  │  HTTPS
  ▼
Cloudflare edge
  │  outbound-only Cloudflare Tunnel
  ▼
cloudflared container
  │  private Docker network
  ▼
frontend (nginx) ──► backend (FastAPI + scheduler + WebSocket)
                         │
                         ├──► MongoDB Atlas
                         └──► optional Ollama container
```

- Oracle Cloud Always Free A1.Flex runs the frontend, backend, and optional AI.
- MongoDB Atlas is the only database. There is no MongoDB container.
- Cloudflare Tunnel provides public HTTPS without opening inbound ports 80/443.
- AWS EC2/Jenkins is a dormant fallback. Do not run both backends at once: the
  scheduler and WebSocket state are in-process by default, so two live backends
  against the same Atlas database would run scheduled scans twice.
- Redis is optional. Add `compose.shared-state.yaml` only when you need shared
  rate limits, scheduler leases, and WebSocket fan-out across backend workers.

## Contents

| Path | Purpose |
|---|---|
| `compose.yaml` | Production stack: backend, frontend, cloudflared, optional Ollama |
| `compose.shared-state.yaml` | Optional Redis overlay for shared rate limits, scheduler leases, and WebSocket fan-out |
| `nginx/onyx.conf` | Frontend proxy with Cloudflare client IP and HTTPS forwarding |
| `.env.example` | Compose settings and hostname |
| `backend.env.example` | Backend application configuration |
| `scripts/install-docker.sh` | Install Docker Engine and Compose on Ubuntu/Debian |
| `scripts/preflight.sh` | Read-only readiness check |
| `scripts/deploy.sh` | Build, start, and verify a deployment |
| `scripts/auto-deploy.sh` | Deploy the latest CI-promoted `production` commit |
| `scripts/deploy-status.sh` | Show what is deployed and compare it with the live `/health` commit |
| `scripts/install-autodeploy.sh` | Install the systemd auto-deploy timer |
| `systemd/onyx-autodeploy.service` | systemd oneshot unit for the auto-deploy check |
| `systemd/onyx-autodeploy.timer` | Runs the auto-deploy check once a minute |
| `scripts/rollback.sh` | Roll back to a previous commit |
| `scripts/smoke-test.sh` | Internal and public health checks |
| `scripts/backup.sh` | Back up the data volume and Atlas |
| `scripts/restore.sh` | Validated backend-volume and Atlas restore |
| `scripts/create-admin.sh` | Create the first administrator |

Runtime state lives outside Git:

```text
deploy/oracle/.env                    # hostname and Compose settings, mode 600
deploy/oracle/backend.env             # application secrets, mode 600
deploy/oracle/secrets/tunnel_token    # Cloudflare token, mode 644 in a 700 directory
deploy/oracle/.state/                 # deployed/previous commit markers, lock, auto-deploy status
deploy/oracle/backups/                # backup archives, mode 700
```

---

## 1. Prerequisites

| Item | Requirement |
|---|---|
| Compute | Oracle Cloud Always Free A1.Flex, 2 OCPU / 12 GB minimum; 4 OCPU / 24 GB if available |
| OS | Ubuntu 24.04 ARM64 (recommended) |
| Disk | 50 GB boot volume minimum; 100 GB+ if running Ollama |
| Database | MongoDB Atlas M0 or larger |
| DNS | A domain managed by Cloudflare |
| Access | SSH key for the `ubuntu` user |

Oracle requires a payment method for identity verification, but Always Free
resources are not charged while they stay within the free limits. Create the
instance in a region with A1 capacity. If capacity is unavailable, retry other
availability domains or regions; do not downgrade to a shape that cannot build
ARM images.

Oracle can reclaim idle Always Free compute, and the public IP is not permanent.
Keep off-instance backups and expect to update the Atlas allowlist if the
instance is rebuilt or its public IP changes.

### Oracle network rules

In the VCN security list, allow only:

| Port | Source | Purpose |
|---|---|---|
| 22 | your administrator IP | SSH |

Do **not** open 80, 443, 8000, 27017, or 11434. Cloudflare Tunnel is outbound.
The stack publishes no host ports.

### Connect and install Docker

```bash
ssh ubuntu@<oracle-public-ip>
sudo apt-get update
sudo apt-get install -y git
sudo install -d -m 0755 -o "$USER" -g "$USER" /opt/onyx
git clone https://github.com/Sagar4173/ONYX.git /opt/onyx/ONYX
cd /opt/onyx/ONYX
sudo bash deploy/oracle/scripts/install-docker.sh
```

Cloning directly into the deployment directory avoids staging code in
world-writable `/tmp` before executing a script with `sudo`.

Log out and back in so the `docker` group membership applies. Membership in
the `docker` group is effectively root-equivalent on this host; do not add
unrelated users to it.

```bash
cd /opt/onyx/ONYX
```

Verify:

```bash
docker --version
docker compose version
docker run --rm hello-world
```

---

## 2. Create the Cloudflare Tunnel

1. Add `ajuna.website` to Cloudflare and delegate its nameservers.
2. Open **Zero Trust → Networks → Tunnels → Create a tunnel**.
3. Choose **Cloudflared**, name it `onyx-oracle`, and save.
4. Add a public hostname:
   - subdomain: `onyx`
   - domain: `ajuna.website`
   - service: `http://frontend:80`
5. Copy the tunnel token.
6. On the Oracle host, store the token as a Compose secret instead of putting
   it in `.env`:

   ```bash
   cd /opt/onyx/ONYX/deploy/oracle
   mkdir -p secrets
   chmod 700 secrets
   read -rsp 'Tunnel token: ' TUNNEL_TOKEN && \
     printf '%s' "$TUNNEL_TOKEN" > secrets/tunnel_token && \
     unset TUNNEL_TOKEN
   chmod 644 secrets/tunnel_token
   ```

   The token file is mode 644 because Compose delivers file secrets as bind
   mounts with the host file's permissions, and the pinned cloudflared image
   runs as UID 65532. The containing `secrets/` directory is mode 700, so other
   host users still cannot traverse to the file.

7. In **SSL/TLS → Overview**, set the encryption mode to **Full**.
8. Enable **Always Use HTTPS** under **SSL/TLS → Edge Certificates**.

The tunnel connects outbound from the Oracle host. No A record to the Oracle
public IP is needed. If an old `onyx` A record points at the AWS Elastic IP,
remove it so the tunnel-created proxied CNAME is authoritative.

`http://frontend:80` is resolved by cloudflared inside the Compose network. It
is not a public address.

---

## 3. Configure MongoDB Atlas

1. Create an M0 cluster (or larger).
2. Create a database user with `readWrite` on the `onyx` database.
3. Get the Oracle host's public IP:

   ```bash
   curl -fsS https://api.ipify.org
   ```

4. Add that IP to **Atlas → Network Access**.
5. Copy the connection string:

   ```text
   mongodb+srv://onyx:<password>@<cluster>/onyx?retryWrites=true&w=majority
   ```

Percent-encode special characters in the password. If the Oracle public IP
changes (for example after stopping and starting the instance), update the
Atlas allowlist.

Atlas M0 limits: 512 MB storage, shared CPU/RAM, roughly 100 operations per
second, and no managed backups. `scripts/backup.sh` provides a `mongodump`
copy, but copy it off the instance. Move to a paid tier before the database
approaches the storage limit.

---

## 4. Create the environment files

```bash
cd /opt/onyx/ONYX/deploy/oracle
cp .env.example .env
cp backend.env.example backend.env
chmod 600 .env backend.env
```

Generate secret values:

```bash
openssl rand -hex 32   # SECRET_KEY
openssl rand -hex 32   # WEBHOOK_SECRET
```

Fill in `.env`:

- `ONYX_DOMAIN` - bare hostname, for example `onyx.example.com`

Fill in `backend.env`:

- `SECRET_KEY` - `openssl rand -hex 32`
- `WEBHOOK_SECRET` - `openssl rand -hex 32`
- `MONGODB_URI` - Atlas URI
- `FRONTEND_URL=https://<your-domain>`
- `CORS_ORIGINS=https://<your-domain>`
- `ALLOWED_ORIGINS=https://<your-domain>`
- AI provider keys, if used

Replace the example hostname in `FRONTEND_URL`, `CORS_ORIGINS`, and
`ALLOWED_ORIGINS` with the same bare hostname used for `ONYX_DOMAIN`. Preflight
checks the origins exactly; wildcard or suffix matches are rejected.

Self-service registration is enabled by default and requires email
verification. New accounts remain pending until the verification link is
opened. Configure `EMAIL_ENABLED=true` and working `SMTP_*`/`EMAIL_*` values
before deploying an open-registration host; preflight rejects incomplete
delivery settings instead of letting new users get stuck pending. For an
invite-only host, set `ALLOW_REGISTRATION=false`. Only on a private host where
unverified accounts are acceptable should you set
`REQUIRE_EMAIL_VERIFICATION=false`. Create the first administrator with
`scripts/create-admin.sh` after the stack is healthy.

The public contact page (`/contact`) posts to `/api/contact`, which emails each
message to `CONTACT_INBOX` (falling back to `EMAIL_FROM`) with the visitor's
address as `Reply-To`. Submissions are rate limited and never written to the
database, so point `CONTACT_INBOX` at a mailbox that actually accepts mail
(Cloudflare Email Routing aliases work well).

Never commit `.env`, `backend.env`, or `secrets/tunnel_token`. All three are
ignored by Git and checked by the preflight script.

Keep edited-copy backups of `backend.env` outside this repository (for example
`/opt/onyx/backups/`). Deployment refuses to run while untracked files exist
under `deploy/oracle/`, so an in-repo `backend.env.bak-*` file blocks auto-deploy.

---

## 5. Deploy

```bash
cd /opt/onyx/ONYX
bash deploy/oracle/scripts/preflight.sh
bash deploy/oracle/scripts/deploy.sh
```

The first build takes roughly 10-20 minutes on 2 ARM cores. The script:

1. validates the host, secrets, Compose file, and nginx config
2. records the previous successful commit
3. builds the backend and frontend images
4. starts the stack without publishing host ports
5. waits for backend and frontend health
6. restarts nginx and cloudflared so they re-resolve Docker DNS
7. runs container, port, internal proxy, and public smoke checks
8. records the deployed commit and asset hashes

The backend health check requires a working Atlas connection. A bad URI or a
missing Atlas network allowlist keeps the container unhealthy, so the deploy
fails instead of reporting success against a broken database.

If any step fails after the stack has started, `deploy.sh` automatically runs
`rollback.sh` against the previous successful commit. Set
`ONYX_AUTO_ROLLBACK=0` to disable this and follow the manual rollback
instructions printed on failure.

If DNS or the tunnel is not ready yet, skip only the public Cloudflare checks.
Container state, host-port exposure, and internal health still run and must
pass:

```bash
ONYX_SKIP_PUBLIC_SMOKE=1 bash deploy/oracle/scripts/deploy.sh
bash deploy/oracle/scripts/smoke-test.sh
```

Create the first administrator after the stack is healthy:

```bash
bash deploy/oracle/scripts/create-admin.sh \
  --email admin@example.com \
  --username admin \
  --full-name "ONYX Administrator"
```

The helper prompts for a password, creates an `admin` account with an active,
verified status, and refuses if an administrator already exists. The password
is never passed on the command line.

Useful checks:

```bash
docker compose -f deploy/oracle/compose.yaml ps
docker compose -f deploy/oracle/compose.yaml logs -f backend
docker compose -f deploy/oracle/compose.yaml logs -f cloudflared
curl -fsS https://onyx.example.com/health
```

---

## 6. Optional local Ollama

Cloud AI providers give better latency and quality on a CPU-only A1.Flex host.
Use Ollama only if you need local inference.

```bash
cd /opt/onyx/ONYX
docker compose -f deploy/oracle/compose.yaml --profile local-ai up -d
docker compose -f deploy/oracle/compose.yaml exec ollama ollama pull qwen2.5-coder:3b
```

Keep in `backend.env`:

```env
AI_LOCAL_BASE_URL=http://ollama:11434/v1
AI_LOCAL_MODEL=qwen2.5-coder:3b
```

A 3B model is the practical ceiling on 12 GB of RAM. Larger models will be
slow and may be killed by the container memory limit. To disable Ollama:

```bash
docker compose -f deploy/oracle/compose.yaml --profile local-ai stop ollama
```

### Scanner availability

The backend image runs as a non-root user (UID 10001), so runtime package
installs are not part of the normal path. It bundles all 14 scanners: Bandit,
Safety, Detect-Secrets, Semgrep `1.182.1`, GitLeaks `8.30.1`, Trivy `0.77.0`,
SOPS `3.13.3`, Checkov `3.4.15` in an isolated `/opt/checkov` virtualenv,
CodeQL `2.27.7` with query packs, Lynis `3.1.7`, Nuclei `3.11.1` with pinned
templates `v10.5.4`, and OWASP ZAP `2.17.1` with headless Java 21, plus the
built-in AI App Security and Dependency Governance scanners. Release binaries
are checksum-verified at build time where upstream publishes checksums, and
the image proof step runs every bundled CLI as the runtime user. ZAP is capped
at `-Xmx1024m` so it fits the container memory limit.

The example `backend.env` enables all 14 scanners (`ENABLE_TRIVY=true`,
`ENABLE_ZAP=true`, `ENABLE_NUCLEI=true`, `ENABLE_CODEQL=true`,
`ENABLE_CHECKOV=true`, `ENABLE_LYNIS=true`). Existing hosts upgrading from an
earlier release should set those lines in `deploy/oracle/backend.env` and
recreate the backend. `GET /health` (`scanners`) and
`GET /api/scanners/health` report the canonical 14-scanner inventory with
enabled/disabled state, availability, versions, and redacted errors; the smoke
test requires all 14 to be active, available, and reporting a version. Verified
live on 2026-12-23 at commit `1337834`: `/health` and `/api/scanners/health`
reported 14 active and 14/14 available with pinned versions, and the Oracle
smoke test passed 0 failures / 0 warnings. Scan-time safety controls remain:
ZAP and Nuclei need an explicitly allowlisted target URL, and Lynis needs
explicit host-audit opt-in. As with any custom tooling, build and pin a backend
image change rather than installing into a running container.

---

## 7. Operations

### Status and logs

```bash
cd /opt/onyx/ONYX
docker compose -f deploy/oracle/compose.yaml ps
docker compose -f deploy/oracle/compose.yaml logs --tail=100 backend
sudo ss -ltnp
```

Expected: no listener on 80, 443, 8000, 27017, or 11434. Cloudflared keeps an
outbound connection.

### Scale backend workers (optional)

The base stack runs one uvicorn worker because scan execution state is
process-local. Shared rate limits, scheduled-scan leases, cancellation flags,
and WebSocket fan-out can be enabled with the Redis overlay:

```bash
cd /opt/onyx/ONYX
docker compose -f deploy/oracle/compose.yaml \
  -f deploy/oracle/compose.shared-state.yaml up -d
```

Raising the worker count is a separate change: add `--workers 2` (or higher) to
the backend `command` in `compose.yaml` and keep the overlay enabled. Then check:

- `/health` reports `services.shared_state = "connected"`.
- A browser receives scan updates while requests land on different workers.
- A scheduled scan runs once, not once per worker.
- Rate-limit counters are shared.

Stop requests reach the worker running the scan through shared cancellation
flags. Scan execution and queuing remain process-local; a queue is still needed
before independent scan workers scale horizontally.

Schedule edits converge across backend workers without a restart: each worker
reconciles its APScheduler jobs with MongoDB every
`SCHEDULE_SYNC_INTERVAL_SECONDS` (default 60). A stale job is also skipped at
execution time if its schedule was disabled or deleted.

If Redis is unreachable while the overlay is enabled, `/health` reports
`degraded`, scheduled scans pause, and the container healthcheck fails. The API
keeps serving with in-process rate limits and local WebSocket delivery.

The deploy and rollback scripts currently include only the base compose file and
use `--remove-orphans`, so a later deploy removes the Redis container. Add the
overlay to their `COMPOSE` arrays before relying on it across redeploys.

### Rotate the tunnel token

Create a new token for the same tunnel in the Cloudflare dashboard, replace
`deploy/oracle/secrets/tunnel_token`, then restart only the connector:

```bash
cd /opt/onyx/ONYX/deploy/oracle
read -rsp 'New tunnel token: ' TUNNEL_TOKEN && \
  printf '%s' "$TUNNEL_TOKEN" > secrets/tunnel_token && \
  unset TUNNEL_TOKEN
chmod 644 secrets/tunnel_token
cd /opt/onyx/ONYX
docker compose -f deploy/oracle/compose.yaml up -d --force-recreate cloudflared
```

### Rotate the webhook secret

Compose injects `WEBHOOK_SECRET` from `backend.env`, so rotate it host-side:

```bash
cd /opt/onyx/ONYX/deploy/oracle
NEW_SECRET="$(openssl rand -hex 32)"
sed -i "s/^WEBHOOK_SECRET=.*/WEBHOOK_SECRET=$NEW_SECRET/" backend.env
unset NEW_SECRET
cd /opt/onyx/ONYX
docker compose -f deploy/oracle/compose.yaml up -d backend
# Recreated containers can change IP; refresh nginx and tunnel DNS caches.
docker compose -f deploy/oracle/compose.yaml restart frontend cloudflared
```

Then update the GitHub webhook. The admin rotation endpoint returns HTTP 409
when the secret is environment-managed instead of falsely reporting success.

### Update

The normal production path is the auto-deploy timer. A push to `master` that
passes every CI job is fast-forwarded to the `production` branch, and the VM
deploys it within about a minute plus the CI duration.

To deploy manually, pause the timer first so it cannot start a second deploy:

```bash
sudo systemctl stop onyx-autodeploy.timer
cd /opt/onyx/ONYX
git checkout master
git pull --ff-only
bash deploy/oracle/scripts/deploy.sh
sudo systemctl start onyx-autodeploy.timer
```

`deploy.sh --pull` performs the pull itself after confirming the worktree is
clean.

### Auto-deploy

```text
push to master
  -> all CI jobs pass
  -> promote-production fast-forwards origin/production
  -> onyx-autodeploy.timer checks origin/production every minute
  -> auto-deploy.sh checks out production and runs deploy.sh
  -> success: deploy.sh records the deployed commit
  -> failure: deploy.sh rolls back, and auto-deploy.sh records the bad SHA
```

Install it once:

```bash
cd /opt/onyx/ONYX
sudo bash deploy/oracle/scripts/install-autodeploy.sh
```

The installer runs the first check immediately and enables the timer. Nothing
is deployed until CI has created the `production` branch.

Useful commands:

```bash
# One glance: host checkout, timer decision, and the commit actually live
bash deploy/oracle/scripts/deploy-status.sh https://onyx.ajuna.website

cat deploy/oracle/.state/auto_deploy_status
journalctl -u onyx-autodeploy.service -f
bash deploy/oracle/scripts/auto-deploy.sh --check
bash deploy/oracle/scripts/auto-deploy.sh --status
```

`https://onyx.ajuna.website/health` reports the commit baked into the running
image as `commit`, so you can confirm a release without SSH:

```bash
curl -fsS https://onyx.ajuna.website/health | grep -o '"commit":"[^"]*"'
```

Timing: promotion happens when CI finishes (a few minutes), then the timer picks
it up within one minute, and the rebuild itself takes a few minutes. A change is
live when `/health` shows its commit and the smoke test passed.

Safety rules:

- `production` is fast-forward-only. An older workflow run cannot move it
  backwards.
- The poller refuses a commit that is not on `origin/master`, or one older than
  the deployed commit.
- The poller uses the same `flock` as deploy, rollback, and backup, so it cannot
  overlap a manual operation.
- A failed deploy is automatically rolled back by `deploy.sh`. The failed SHA is
  recorded in `.state/auto_deploy_failed_commit` and is skipped until a newer
  commit is promoted.
- A manual `rollback.sh` records the commit it rolled back from so the timer does
  not immediately redeploy it.

Retry a recorded failure after fixing the cause (for example, a bad host
setting):

```bash
bash deploy/oracle/scripts/auto-deploy.sh --clear-failure
```

Pause or resume the timer:

```bash
sudo systemctl stop onyx-autodeploy.timer
sudo systemctl start onyx-autodeploy.timer
```

Failure output goes to journald and `.state/auto_deploy_status`. No external
notification channel is configured.

### Rollback

```bash
bash deploy/oracle/scripts/rollback.sh
# or a specific full commit:
bash deploy/oracle/scripts/rollback.sh <40-character-sha>
```

Rollback restores code and images, not Atlas data or the backend volume. The
checkout is left in detached HEAD state. If auto-deploy is enabled, the timer
skips the rolled-back commit and resumes at the next promoted commit; the next
run checks out the local `production` branch automatically. Without auto-deploy,
resume normal deploys with:

```bash
git checkout master && git pull --ff-only
```

A failed deploy attempts this automatically (see [Deploy](#5-deploy)). Manual
rollback is still required when the failure happens before the stack starts or
when `ONYX_AUTO_ROLLBACK=0` is set. Both paths build the target image with
`ONYX_GIT_COMMIT` set to the rollback commit so `/health` reports the commit
actually running. Verified on 2026-12-23 at `b788880`: automatic rollback from
a drill commit that forced the smoke test to fail returned to `b788880`, and a
manual rollback to `730ea06` completed in 64 seconds with `/health` reporting
`730ea06`; `production` was then resumed to `b788880`.

### Backups

```bash
bash deploy/oracle/scripts/backup.sh
```

This writes `backend-data-*.tar.gz`, `atlas-*.archive.gz`, and a SHA-256 file
to `deploy/oracle/backups/` (mode 700; archives are mode 600). The backend is
stopped before the volume tar and stays stopped through the Atlas dump, so
plan downtime of up to `ONYX_BACKUP_TIMEOUT` (default 3600 seconds) plus the
volume tar time. Run it in a low-traffic window. When the dump finishes,
`backup.sh` restarts the backend and waits for its health check; the script
fails and prints logs if the backend does not become healthy, but the backup
archives are already complete at that point. The volume contains `knowledge.db`,
`ml_anomaly_detection.db`, and `ml_models`.

If the backend is already stopped, the script skips stopping and restarting it.
If the script is interrupted after stopping a running backend, its exit trap
attempts to start the backend again.

Copy the archives off the instance, preferably encrypted. `backup.sh` uses the
pinned `mongo:8.0.34` tools by default; override `ONYX_MONGO_TOOLS_IMAGE` if the
Atlas cluster uses another major version, and use the same image to restore.
Backup, deploy, and rollback share a lock, so a scheduled backup cannot overlap
a deployment.

Example cron entry (the user must be in the `docker` group; log to the home
directory because the non-root operator cannot write `/var/log`):

```cron
0 2 * * * cd /opt/onyx/ONYX && bash deploy/oracle/scripts/backup.sh >> "$HOME/onyx-backup.log" 2>&1
```

Restore from a validated backup. The restore script verifies the checksum for
each archive used by the selected mode, tests the archives, extracts the volume
into a staging volume, snapshots the live volume, and only then swaps the data.
Atlas is restored with `--drop` while the backend is stopped, after taking a
fresh pre-restore dump:

```bash
cd /opt/onyx/ONYX
bash deploy/oracle/scripts/restore.sh backend 20261029T020000Z
bash deploy/oracle/scripts/restore.sh atlas 20261029T020000Z
# or both:
bash deploy/oracle/scripts/restore.sh all 20261029T020000Z
```

The script prompts for `RESTORE`. Set `ONYX_RESTORE_YES=1` for automation. If a
restore fails, the backend is restarted. If replacing the live volume fails
partway through, the script first tries to recover the volume from the
pre-restore snapshot; if that recovery also fails, it leaves the backend
stopped to avoid serving partial data. Set `ONYX_KEEP_RESTORE_VOLUME=1` to
retain the staging volume for inspection; otherwise it is removed. Pre-restore
snapshots carry a per-attempt timestamp, so retrying a failed restore does not
overwrite the safety copy from the previous attempt. Test a restore before
relying on backups. Cross-major-version dump and restore is not supported by the
tools; keep the dump image and the target Atlas major version aligned.

`restore.sh` filters the Atlas archive to `DATABASE_NAME.*`. If the backup was
taken under a different database name, set `DATABASE_NAME` in `backend.env` to
match the archive before restoring. The post-restore check exports
`DATABASE_NAME`, confirms that collections exist, and fails loudly if the
`mongosh` verification command errors; it does not confirm that every
collection came from the archive. Verified in place on 2026-12-23 at `b788880`
with stamp `20261223T131557Z`: checksums and gzip integrity passed, backup took
40 seconds, restore took 76 seconds, Atlas held 27 collections and 4 users
before and after, `/health` was healthy, and the smoke test passed 0/0.
Verified on 2026-12-27 at `f540744` with stamp `20261227T082929Z`: backup took
43.39 seconds; AES-256-GCM encrypted archives were copied off-instance with a
DPAPI-protected key, and checksums and gzip integrity passed off-instance
after temporary decryption; an isolated scratch Compose restore completed in
22.83 seconds with 27 collections, 9 users, 9 projects, 17 reports, and 1
schedule. Scratch-only temporary accounts verified authenticated login,
reports, authorization boundaries, and a scheduled scan after restore; cleanup
restored baseline counts and removed the scratch stack and plaintext staging.
Keep a second independent copy of the encrypted archives and key, and repeat
off-instance restore drills periodically.

Store `.env`, `backend.env`, and `secrets/tunnel_token` in a secrets manager;
they are not in the backup archives.

---

## 8. Migrating from AWS

1. Disable the Jenkins job and stop the AWS backend:

   ```bash
   sudo systemctl stop onyx-backend
   ```

2. Take an Atlas backup.
3. Copy `backend/data` and any legacy ML state from AWS. The current layout
   keeps ML state inside `backend/data`; older hosts may still have it at the
   backend root, so include both paths when present:

   ```bash
   tar -czf "$HOME/onyx-backend-data.tar.gz" \
     -C /home/ec2-user/ONYX/backend/data .
   tar -czf "$HOME/onyx-ml-state.tar.gz" \
     -C /home/ec2-user/ONYX/backend ml_anomaly_detection.db ml_models \
     2>/dev/null || rm -f "$HOME/onyx-ml-state.tar.gz"
   scp "$HOME/onyx-backend-data.tar.gz" ubuntu@<oracle-ip>:"$HOME/"
   [ ! -f "$HOME/onyx-ml-state.tar.gz" ] || \
     scp "$HOME/onyx-ml-state.tar.gz" ubuntu@<oracle-ip>:"$HOME/"
   ```

4. Restore them into the Oracle volume:

   ```bash
   docker run --rm \
     -v onyx-oracle_backend_data:/data \
     -v "$HOME:/backup:ro" \
     alpine:3.20 \
     sh -c 'tar -xzf /backup/onyx-backend-data.tar.gz -C /data && \
            [ ! -f /backup/onyx-ml-state.tar.gz ] || \
            tar -xzf /backup/onyx-ml-state.tar.gz -C /data; \
            chown -R 10001:10001 /data'
   ```

5. Reuse the same Atlas URI and generate fresh application secrets.
6. Deploy Oracle and pass the smoke test.
7. Move the `onyx` DNS record to the Cloudflare Tunnel hostname.
8. Stop or terminate the EC2 instance. Keep an AMI/snapshot only if you need a
   rollback window.

Never leave both backends running against the same Atlas database. If DNS is
switched back to AWS, stop the Oracle stack first.

### Migrating back to AWS

The EC2/Jenkins assets remain in `deploy/` and `Jenkinsfile`. To move back:

1. Stop the Oracle stack so it no longer runs scheduled scans or opens
   WebSockets:

   ```bash
   cd /opt/onyx/ONYX
   docker compose -f deploy/oracle/compose.yaml down
   ```

   `down` keeps the `onyx-oracle_backend_data` volume. Do not pass `-v`.

2. Copy the backend volume to the EC2 host. The archive contains SQLite and ML
   state, not secrets:

   ```bash
   docker run --rm -v onyx-oracle_backend_data:/data:ro alpine:3.20 \
     tar -czf - -C /data . > "$HOME/onyx-oracle-data.tar.gz"
   scp "$HOME/onyx-oracle-data.tar.gz" ec2-user@<aws-ip>:"$HOME/"
   ```

3. On the EC2 host, restore it into the existing backend data directory and
   fix ownership for the service user:

   ```bash
   cd /home/ec2-user/ONYX
   tar -xzf "$HOME/onyx-oracle-data.tar.gz" -C backend/data
   sudo chown -R ec2-user:ec2-user backend/data
   ```

4. Keep using the same Atlas cluster, or restore the Atlas archive if the
   database moved. Update the Atlas network access list for the Elastic IP.
5. Re-enable the Jenkins job, start the backend, and verify it before switching
   traffic: `sudo systemctl start onyx-backend`, then follow
   [`deploy/README.md`](../README.md).
6. Point the Cloudflare DNS record back at the Elastic IP and restore the
   AWS TLS path, or keep using the tunnel only if it is re-pointed at AWS.
7. Leave the Oracle stack stopped. Do not run both backends against Atlas.

---

## 9. Troubleshooting

| Symptom | Check |
|---|---|
| Cloudflare error 1033 | `docker compose ... logs cloudflared`; token invalid, tunnel not connected, or the token file is not mode 644 |
| cloudflared logs `permission denied` | Token file must be mode 644 inside a mode 700 `secrets/` directory; cloudflared runs as UID 65532 |
| Public 502, internal healthy | Tunnel public hostname must be `http://frontend:80`; restart cloudflared |
| Public 524 on a long AI request | Cloudflare's proxied-request timeout is about 100 seconds; keep AI timeouts below it or stream the response |
| 502 after a backend redeploy | `deploy.sh` restarts frontend and cloudflared to refresh Docker DNS; rerun it |
| Backend restarts repeatedly | `backend.env` placeholders, `SECRET_KEY` length, Atlas URI, memory limit |
| Atlas connection timeout | Oracle public IP missing from Atlas Network Access |
| `npm ci` or pip build killed | Host out of memory; use 4 OCPU / 24 GB or add swap |
| Disk full | `docker system prune -af`, remove old backups/models |
| WebSocket fails | Confirm `/ws` is proxied and the page is HTTPS; check browser network tab |
| Registration rejected | `ALLOW_REGISTRATION=false` in `backend.env`; set it to `true` and restart the backend |
| Login works but redirects are HTTP | `X-Forwarded-Proto https` in `nginx/onyx.conf`; Cloudflare SSL mode |
| `docker compose` permission denied | `sudo usermod -aG docker $USER`, then log out and back in |
| Preflight reports a published port | Remove any `ports:` entry from `compose.yaml` |
| Deployment rollback needed | `bash deploy/oracle/scripts/rollback.sh` |

For backend logs:

```bash
docker compose -f deploy/oracle/compose.yaml logs --tail=200 backend
docker compose -f deploy/oracle/compose.yaml exec backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())"
```

---

## 10. Definition of done

- `preflight.sh` reports zero failures.
- `smoke-test.sh` reports zero failures.
- `https://<domain>/health` reports `"status": "healthy"`.
- Cloudflare shows the tunnel as healthy and the public hostname routes to
  `http://frontend:80`.
- `docker compose ps` shows backend, frontend, and cloudflared healthy.
- No host port is published; Oracle ingress allows only SSH.
- MongoDB Atlas is the only database; no `mongodb` container exists.
- A backup has been created and a restore has been tested.
- A rollback has been tested once.
- The AWS backend is stopped and Jenkins is disabled for this environment.
- No secret is committed to Git or printed in logs.
