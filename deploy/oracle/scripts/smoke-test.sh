#!/usr/bin/env bash
#
# Verify the ONYX Oracle stack internally and through Cloudflare.
#
# Usage:
#   ./deploy/oracle/scripts/smoke-test.sh
#   ONYX_SKIP_PUBLIC_SMOKE=1 ./deploy/oracle/scripts/smoke-test.sh
#   ONYX_BASE_URL=https://staging.example.com ./deploy/oracle/scripts/smoke-test.sh
#
# ONYX_SKIP_PUBLIC_SMOKE only skips the public Cloudflare path. Container
# state, port exposure, internal health, and proxy checks always run.
#
set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="$(cd -- "$COMPOSE_DIR/../.." && pwd)"
ENV_FILE="$COMPOSE_DIR/.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"

env_value() {
    local file="$1"
    local key="$2"
    grep -m1 "^${key}=" "$file" 2>/dev/null | cut -d= -f2- | tr -d '\r' || true
}

DOMAIN="$(env_value "$ENV_FILE" ONYX_DOMAIN)"
BASE_URL="${ONYX_BASE_URL:-}"
if [ -z "$BASE_URL" ] && [ -n "$DOMAIN" ]; then
    BASE_URL="https://$DOMAIN"
fi
TIMEOUT="${ONYX_CURL_TIMEOUT:-20}"

PUBLIC_CHECKS=1
if [ "${ONYX_SKIP_PUBLIC_SMOKE:-0}" = "1" ]; then
    PUBLIC_CHECKS=0
fi

FAILURES=0
WARNINGS=0

pass() { printf 'PASS  %s\n' "$*"; }
warn() { printf 'WARN  %s\n' "$*"; WARNINGS=$((WARNINGS + 1)); }
fail() { printf 'FAIL  %s\n' "$*"; FAILURES=$((FAILURES + 1)); }

check_status() {
    local name="$1"
    local url="$2"
    local code
    code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT" "$url" 2>/dev/null || true)"
    if [ "$code" = "200" ]; then
        pass "$name (200)"
    else
        fail "$name returned ${code:-no response}"
    fi
}

summary() {
    printf '\nSummary: %d failure(s), %d warning(s)\n' "$FAILURES" "$WARNINGS"
    if [ "$FAILURES" -gt 0 ]; then
        exit 1
    fi
}

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
    echo "ERROR: Docker Compose is required." >&2
    exit 1
fi

COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")

printf 'ONYX Oracle smoke test\n'
printf 'Base URL: %s\n' "${BASE_URL:-skipped}"
printf 'Commit:   %s\n\n' "$(git -C "$PROJECT_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"

# ---------------------------------------------------------------------------
# Containers
# ---------------------------------------------------------------------------
for service in backend frontend cloudflared; do
    cid="$("${COMPOSE[@]}" ps -q "$service" 2>/dev/null || true)"
    if [ -z "$cid" ]; then
        fail "service has no container: $service"
        continue
    fi

    state="$(docker inspect -f '{{.State.Status}}' "$cid" 2>/dev/null || echo unknown)"
    health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null || echo unknown)"

    if [ "$state" != "running" ]; then
        fail "service is $state: $service"
    elif [ "$health" = "unhealthy" ]; then
        fail "service is unhealthy: $service"
    elif [ "$health" = "starting" ]; then
        warn "service is still starting: $service"
    else
        pass "service running: $service (health: $health)"
    fi
done

# No container may publish a host port.
for mapping in "backend 8000" "frontend 80" "ollama 11434"; do
    # shellcheck disable=SC2086
    set -- $mapping
    published="$("${COMPOSE[@]}" port "$1" "$2" 2>/dev/null || true)"
    # Compose v5 reports ":0" for a port that the image exposes but that is
    # not published to the host. Treat that as no host mapping; an actual
    # mapping looks like "0.0.0.0:8000" or "[::]:8000".
    case "$published" in
        ""|":0"|"0.0.0.0:0"|"[::]:0")
            pass "service $1 does not publish host port $2"
            ;;
        *)
            fail "service $1 publishes host port $2 ($published)"
            ;;
    esac
done

# ---------------------------------------------------------------------------
# Internal health
# ---------------------------------------------------------------------------
backend_body="$("${COMPOSE[@]}" exec -T backend python -c \
    "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=10).read().decode())" \
    2>/dev/null || true)"
if printf '%s' "$backend_body" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"healthy"'; then
    pass "backend health endpoint reports healthy"
elif [ -n "$backend_body" ]; then
    fail "backend health endpoint did not report healthy"
else
    fail "backend health endpoint did not respond inside the container"
fi

scanner_summary="$("${COMPOSE[@]}" exec -T backend python -c \
    "import json, sys, urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=15)); s=d.get('scanners') or {}; details=s.get('details') or {}; total=s.get('total'); active=s.get('active'); enabled=s.get('enabled'); disabled=s.get('disabled'); ok=isinstance(total, int) and total == 14 and active == 14 and enabled == 14 and disabled == 0 and len(details) == 14; print('total=%s active=%s enabled=%s disabled=%s' % (total, active, enabled, disabled)) if ok else None; sys.exit(0 if ok else 1)" \
    2>/dev/null)"
scanner_exit=$?
if [ "$scanner_exit" -eq 0 ] && [ -n "$scanner_summary" ]; then
    pass "backend scanner health reports all 14 scanners active ($scanner_summary)"
else
    fail "backend scanner health did not report all 14 scanners active"
fi

# Cold container startup can make a scanner's first version probe exceed its
# per-command budget while all scanner binaries initialize. Keep the failure
# meaningful by retrying a bounded number of times before failing the deploy.
scanner_versions=""
scanner_versions_exit=1
for _attempt in 1 2 3; do
    scanner_versions="$("${COMPOSE[@]}" exec -T backend python -c \
        "import json, sys, urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/scanners/health', timeout=60)); s=d.get('scanners') or {}; ok=d.get('overall_status') == 'healthy' and d.get('total_count') == 14 and d.get('enabled_count') == 14 and d.get('available_count') == 14 and d.get('disabled_count') == 0 and len(s) == 14 and all(v.get('status') == 'available' and v.get('state') == 'active' and v.get('enabled') is True and str(v.get('version', '')) not in ('', 'N/A', 'unknown') for v in s.values()); print('overall=%s available=%s/%s versions=%s' % (d.get('overall_status'), d.get('available_count'), d.get('total_count'), ','.join('%s=%s' % (k, v.get('version')) for k, v in sorted(s.items())))) if ok else None; sys.exit(0 if ok else 1)" \
        2>/dev/null)"
    scanner_versions_exit=$?
    if [ "$scanner_versions_exit" -eq 0 ] && [ -n "$scanner_versions" ]; then
        break
    fi
    if [ "$_attempt" -lt 3 ]; then
        sleep 5
    fi
done
if [ "$scanner_versions_exit" -eq 0 ] && [ -n "$scanner_versions" ]; then
    pass "backend scanner version checks report all 14 available ($scanner_versions)"
else
    fail "backend scanner version checks did not report all 14 scanners available"
fi

frontend_body="$("${COMPOSE[@]}" exec -T frontend wget -qO- http://127.0.0.1/health 2>/dev/null || true)"
if printf '%s' "$frontend_body" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"healthy"'; then
    pass "frontend nginx proxies /health to a healthy backend"
else
    fail "frontend nginx could not reach a healthy backend"
fi

if [ "$PUBLIC_CHECKS" -eq 0 ]; then
    printf '\nPublic Cloudflare checks skipped (ONYX_SKIP_PUBLIC_SMOKE=1).\n'
    summary
    exit 0
fi

if [ -z "$BASE_URL" ]; then
    fail "ONYX_DOMAIN is missing and ONYX_BASE_URL is not set"
    summary
    exit 1
fi

# ---------------------------------------------------------------------------
# Public path through Cloudflare Tunnel
# ---------------------------------------------------------------------------
# cloudflared reconnects asynchronously after a restart, and Cloudflare may
# briefly return 502 while the tunnel registers. Wait before judging the stack.
public_health_code=""
for _attempt in $(seq 1 12); do
    public_health_code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 5 "$BASE_URL/health" 2>/dev/null || true)"
    if [ "$public_health_code" = "200" ]; then
        break
    fi
    sleep 2
done
if [ "$public_health_code" = "200" ]; then
    pass "tunnel is serving public traffic"
else
    fail "public health did not return 200 after about 80s (last: ${public_health_code:-no response})"
fi

check_status "public root" "$BASE_URL/"
check_status "public health" "$BASE_URL/health"
check_status "public stats API" "$BASE_URL/api/stats/public"

spa_code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT" "$BASE_URL/dashboard" 2>/dev/null || true)"
if [ "$spa_code" = "200" ]; then
    pass "SPA fallback (/dashboard)"
else
    fail "SPA fallback (/dashboard) returned ${spa_code:-no response}"
fi

health_body="$(curl -fsS --max-time "$TIMEOUT" "$BASE_URL/health" 2>/dev/null || true)"
if printf '%s' "$health_body" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"healthy"'; then
    pass "public health body reports healthy"
else
    fail "public health body did not report healthy"
fi

headers="$(curl -fsS -D - -o /dev/null --max-time "$TIMEOUT" "$BASE_URL/" 2>/dev/null || true)"
if printf '%s' "$headers" | grep -qi '^X-Content-Type-Options:[[:space:]]*nosniff'; then
    pass "security header: X-Content-Type-Options"
else
    fail "missing security header: X-Content-Type-Options"
fi

if printf '%s' "$headers" | grep -qi '^X-Frame-Options:[[:space:]]*DENY'; then
    pass "security header: X-Frame-Options"
else
    fail "missing security header: X-Frame-Options"
fi

if printf '%s' "$headers" | grep -qi '^Strict-Transport-Security:'; then
    pass "security header: Strict-Transport-Security"
else
    fail "missing security header: Strict-Transport-Security"
fi

if printf '%s' "$headers" | grep -qi '^cf-ray:'; then
    pass "response is served through Cloudflare"
else
    fail "no cf-ray header; DNS is not proxied through Cloudflare Tunnel"
fi

if [ -n "$DOMAIN" ]; then
    redirect_code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT" "http://$DOMAIN/" 2>/dev/null || true)"
    if [ "$redirect_code" = "301" ] || [ "$redirect_code" = "308" ]; then
        pass "HTTP redirects to HTTPS ($redirect_code)"
    else
        fail "HTTP did not redirect to HTTPS (returned ${redirect_code:-no response}); enable Always Use HTTPS in Cloudflare"
    fi
fi

summary
