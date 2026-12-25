#!/usr/bin/env bash
#
# Read-only readiness check for the ONYX Oracle Cloud deployment.
# Run as the deployment user (for example, "ubuntu"), not as root.
#
set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="$(cd -- "$COMPOSE_DIR/../.." && pwd)"

ENV_FILE="$COMPOSE_DIR/.env"
BACKEND_ENV="$COMPOSE_DIR/backend.env"
COMPOSE_PATH="$COMPOSE_DIR/compose.yaml"

ERRORS=0
WARNINGS=0

pass() { printf 'PASS  %s\n' "$*"; }
warn() { printf 'WARN  %s\n' "$*"; WARNINGS=$((WARNINGS + 1)); }
fail() { printf 'FAIL  %s\n' "$*"; ERRORS=$((ERRORS + 1)); }

env_value() {
    local file="$1"
    local key="$2"
    grep -m1 "^${key}=" "$file" 2>/dev/null | cut -d= -f2- | tr -d '\r' || true
}

check_env_mode() {
    local label="$1"
    local file="$2"
    local mode
    mode="$(stat -c '%a' "$file" 2>/dev/null || echo unknown)"
    case "$mode" in
        600|400)
            pass "$label permissions: $mode"
            ;;
        *)
            fail "$label must be mode 600 or 400 (found $mode); run chmod 600 $file"
            ;;
    esac
}

check_tunnel_token_mode() {
    local mode
    local dir_mode
    mode="$(stat -c '%a' "$TOKEN_FILE" 2>/dev/null || echo unknown)"
    case "$mode" in
        644|444)
            pass "tunnel token permissions: $mode (readable by cloudflared UID 65532)"
            ;;
        *)
            fail "deploy/oracle/secrets/tunnel_token must be mode 644 or 444 (found $mode). Compose bind-mounts the file with host permissions and cloudflared runs as UID 65532, so a 600/400 file is unreadable; run chmod 644 $TOKEN_FILE"
            ;;
    esac

    dir_mode="$(stat -c '%a' "$COMPOSE_DIR/secrets" 2>/dev/null || echo unknown)"
    case "$dir_mode" in
        700)
            pass "secrets directory permissions: 700"
            ;;
        *)
            fail "deploy/oracle/secrets must be mode 700 (found $dir_mode) so the 0644 token file stays private on the host; run chmod 700 $COMPOSE_DIR/secrets"
            ;;
    esac
}

check_command() {
    local name="$1"
    if command -v "$name" >/dev/null 2>&1; then
        pass "command available: $name"
    else
        fail "missing command: $name"
    fi
}

origin_list_contains() {
    local list="$1"
    local domain="$2"
    printf '%s' "$list" \
        | tr ',' '\n' \
        | sed 's/^[[:space:]]*//;s/[[:space:]]*$//' \
        | grep -Fqx "https://$domain"
}

printf 'ONYX Oracle deployment preflight\n'
printf 'Project: %s\n' "$PROJECT_DIR"
printf 'Compose: %s\n\n' "$COMPOSE_PATH"

if [ "$(id -u)" -eq 0 ]; then
    warn "running as root; prefer the deployment user (for example, 'ubuntu')"
fi

# ---------------------------------------------------------------------------
# Host
# ---------------------------------------------------------------------------
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    if [ "${ID:-}" = "ubuntu" ] && [ "${VERSION_ID:-}" = "24.04" ]; then
        pass "operating system: Ubuntu 24.04"
    elif [ "${ID:-}" = "ubuntu" ] || [ "${ID:-}" = "debian" ]; then
        warn "recommended OS is Ubuntu 24.04; found ${PRETTY_NAME:-unknown}"
    else
        warn "recommended OS is Ubuntu 24.04; found ${PRETTY_NAME:-unknown}"
    fi
else
    warn "cannot read /etc/os-release; expected Ubuntu 24.04"
fi

case "$(uname -m)" in
    aarch64|arm64)
        pass "architecture: ARM64 (A1.Flex)"
        ;;
    x86_64|amd64)
        pass "architecture: x86_64"
        ;;
    *)
        warn "unexpected architecture: $(uname -m)"
        ;;
esac

for command_name in git curl openssl awk ss flock timeout tar gzip sha256sum; do
    check_command "$command_name"
done

if command -v docker >/dev/null 2>&1; then
    pass "docker available: $(docker --version 2>/dev/null)"
    if docker info >/dev/null 2>&1; then
        pass "Docker daemon reachable without sudo"
    else
        fail "cannot access the Docker daemon; run 'sudo usermod -aG docker \$USER', then log out and back in"
    fi
    if docker compose version >/dev/null 2>&1; then
        pass "docker compose available: $(docker compose version --short 2>/dev/null || docker compose version)"
    else
        fail "Docker Compose plugin is missing; run 'sudo bash deploy/oracle/scripts/install-docker.sh'"
    fi
else
    fail "Docker is not installed; run 'sudo bash deploy/oracle/scripts/install-docker.sh'"
fi

memory_kb="$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null || true)"
if [ -n "$memory_kb" ] && [ "$memory_kb" -ge 11534336 ]; then
    pass "at least 11 GiB RAM (Ollama-capable)"
elif [ -n "$memory_kb" ] && [ "$memory_kb" -ge 7340032 ]; then
    pass "at least 7 GiB RAM"
else
    warn "less than 7 GiB RAM; scans and local Ollama may be constrained"
fi

available_kb="$(df -Pk "$COMPOSE_DIR" 2>/dev/null | awk 'NR==2 {print $4}')"
if [ -n "$available_kb" ] && [ "$available_kb" -ge 20971520 ]; then
    pass "at least 20 GiB free disk space"
elif [ -n "$available_kb" ] && [ "$available_kb" -ge 5242880 ]; then
    warn "less than 20 GiB free disk space; images, models, and backups share it"
else
    fail "less than 5 GiB free disk space"
fi

# ---------------------------------------------------------------------------
# Repository and assets
# ---------------------------------------------------------------------------
GIT_CHECKOUT=0
if git -C "$PROJECT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    GIT_CHECKOUT=1
    pass "git checkout present: $PROJECT_DIR"
else
    fail "git checkout missing: $PROJECT_DIR"
fi

for asset in "$COMPOSE_PATH" "$COMPOSE_DIR/nginx/onyx.conf"; do
    if [ -f "$asset" ]; then
        pass "asset present: ${asset#"$PROJECT_DIR"/}"
    else
        fail "asset missing: $asset"
    fi
done

if [ -f "$ENV_FILE" ]; then
    pass "Compose environment file present"
    check_env_mode "deploy/oracle/.env" "$ENV_FILE"
    if [ -r "$ENV_FILE" ]; then
        pass "Compose environment file readable"
    else
        fail "Compose environment file is not readable by $(id -un)"
    fi
else
    fail "missing deploy/oracle/.env; copy .env.example and fill it in"
fi

if [ -f "$BACKEND_ENV" ]; then
    pass "backend environment file present"
    check_env_mode "deploy/oracle/backend.env" "$BACKEND_ENV"
    if [ -r "$BACKEND_ENV" ]; then
        pass "backend environment file readable"
    else
        fail "backend environment file is not readable by $(id -un)"
    fi
else
    fail "missing deploy/oracle/backend.env; copy backend.env.example and fill it in"
fi

TOKEN_FILE="$COMPOSE_DIR/secrets/tunnel_token"
if [ -f "$TOKEN_FILE" ]; then
    pass "Cloudflare tunnel token file present"
    check_tunnel_token_mode
else
    fail "missing deploy/oracle/secrets/tunnel_token; create it with the Cloudflare tunnel token"
fi

if [ "$GIT_CHECKOUT" -eq 1 ]; then
    for secret_file in \
        deploy/oracle/.env \
        deploy/oracle/backend.env \
        deploy/oracle/secrets/tunnel_token; do
        if git -C "$PROJECT_DIR" ls-files --error-unmatch "$secret_file" >/dev/null 2>&1; then
            fail "$secret_file is tracked by Git; remove it from the index and rotate its secrets"
        else
            pass "$secret_file is not tracked by Git"
        fi
    done
fi

# ---------------------------------------------------------------------------
# Compose settings
# ---------------------------------------------------------------------------
DOMAIN=""
if [ -f "$ENV_FILE" ]; then
    domain_value="$(env_value "$ENV_FILE" ONYX_DOMAIN)"

    case "$domain_value" in
        ""|*REPLACE_WITH*|*://*|*/*)
            fail "ONYX_DOMAIN must be a bare hostname such as onyx.ajuna.website"
            ;;
        *)
            if printf '%s' "$domain_value" | grep -Eq '^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$' \
                && printf '%s' "$domain_value" | grep -q '\.'; then
                DOMAIN="$domain_value"
                pass "ONYX_DOMAIN: $DOMAIN"
            else
                fail "ONYX_DOMAIN is not a valid hostname: $domain_value"
            fi
            ;;
    esac

fi

if [ -f "$TOKEN_FILE" ]; then
    tunnel_token="$(tr -d '\r\n' < "$TOKEN_FILE" 2>/dev/null || true)"
    case "$tunnel_token" in
        ""|*REPLACE_WITH*)
            fail "tunnel token file is empty or still a placeholder"
            ;;
        *)
            if [ "${#tunnel_token}" -ge 50 ]; then
                pass "tunnel token file is set (${#tunnel_token} characters)"
            else
                fail "tunnel token looks too short; copy the full tunnel token"
            fi
            ;;
    esac
fi

if [ -f "$COMPOSE_PATH" ] && command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    COMPOSE=(docker compose --project-directory "$COMPOSE_DIR" --env-file "$ENV_FILE" -f "$COMPOSE_PATH")

    if compose_error="$("${COMPOSE[@]}" config --quiet 2>&1)"; then
        pass "Compose configuration is valid"

        compose_config="$("${COMPOSE[@]}" config 2>/dev/null || true)"
        if printf '%s\n' "$compose_config" | grep -Eq '^[[:space:]]+ports:'; then
            fail "Compose publishes a host port; the Oracle stack must be reachable only through Cloudflare Tunnel"
        else
            pass "Compose publishes no host ports"
        fi

        compose_services="$("${COMPOSE[@]}" config --services 2>/dev/null || true)"
        if printf '%s\n' "$compose_services" | grep -qx 'mongodb'; then
            fail "Compose defines a mongodb service; this stack must use MongoDB Atlas only"
        else
            pass "Compose defines no MongoDB service"
        fi
        for required_service in backend frontend cloudflared; do
            if printf '%s\n' "$compose_services" | grep -qx "$required_service"; then
                pass "Compose service present: $required_service"
            else
                fail "Compose service missing: $required_service"
            fi
        done
    else
        fail "Compose configuration is invalid: ${compose_error:-unknown error}"
    fi
fi

# ---------------------------------------------------------------------------
# Application settings
# ---------------------------------------------------------------------------
if [ -f "$BACKEND_ENV" ]; then
    if awk '!/^[[:space:]]*#/ && /REPLACE_WITH_/ { found = 1 } END { exit !found }' "$BACKEND_ENV"; then
        fail "backend.env still contains REPLACE_WITH_ placeholders"
    else
        pass "backend.env has no REPLACE_WITH_ placeholders"
    fi

    secret_key="$(env_value "$BACKEND_ENV" SECRET_KEY)"
    case "$secret_key" in
        ""|*REPLACE_WITH*|changeme*|secret*|password*)
            fail "SECRET_KEY is missing, a placeholder, or a common weak value"
            ;;
        *)
            if [ "${#secret_key}" -ge 64 ]; then
                pass "SECRET_KEY is at least 64 characters"
            elif [ "${#secret_key}" -ge 32 ]; then
                warn "SECRET_KEY is 32-63 characters; prefer 'openssl rand -hex 32' (64 characters)"
            else
                fail "SECRET_KEY is shorter than 32 characters"
            fi
            ;;
    esac

    mongodb_uri="$(env_value "$BACKEND_ENV" MONGODB_URI)"
    case "$mongodb_uri" in
        ""|*REPLACE_WITH*)
            fail "MONGODB_URI is missing or still a placeholder"
            ;;
        *"<"*|*">"*)
            fail "MONGODB_URI still contains angle-bracket placeholders; substitute and percent-encode the password"
            ;;
        *localhost*|*127.0.0.1*|mongodb://mongodb:*|mongodb://mongo:*)
            fail "MONGODB_URI points at a local container; this stack must use MongoDB Atlas"
            ;;
        mongodb+srv://*)
            pass "MONGODB_URI uses Atlas SRV"
            ;;
        mongodb://*)
            warn "MONGODB_URI is not an SRV URI; confirm it targets Atlas, not a local host"
            ;;
        *)
            fail "MONGODB_URI does not look like a MongoDB connection string"
            ;;
    esac

    environment_value="$(env_value "$BACKEND_ENV" ENVIRONMENT)"
    if [ "$environment_value" = "production" ]; then
        pass "ENVIRONMENT=production"
    else
        warn "ENVIRONMENT is not production (found: ${environment_value:-unset})"
    fi

    debug_value="$(env_value "$BACKEND_ENV" DEBUG)"
    if [ "$debug_value" = "false" ]; then
        pass "DEBUG=false"
    else
        warn "DEBUG is not false (found: ${debug_value:-unset})"
    fi

    workers_value="$(env_value "$BACKEND_ENV" WORKERS)"
    if [ "$workers_value" = "1" ]; then
        pass "WORKERS=1 (default in-process state)"
    elif [ -z "$workers_value" ]; then
        warn "WORKERS is unset; compose.yaml pins one worker"
    else
        warn "WORKERS=$workers_value is ignored; compose.yaml pins one worker. Use compose.shared-state.yaml and edit the backend command to scale."
    fi

    webhook_secret="$(env_value "$BACKEND_ENV" WEBHOOK_SECRET)"
    if [ "${#webhook_secret}" -ge 32 ] && [ "$webhook_secret" != "REPLACE_WITH_openssl_rand_hex_32" ]; then
        pass "WEBHOOK_SECRET is configured"
    else
        warn "WEBHOOK_SECRET is missing, short, or a placeholder; webhook endpoints will fail closed"
    fi

    for path_setting in KNOWLEDGE_DB_PATH ML_ANOMALY_DB_PATH ML_MODELS_PATH; do
        path_value="$(env_value "$BACKEND_ENV" "$path_setting")"
        case "$path_value" in
            data/*)
                pass "$path_setting is inside the persistent backend volume"
                ;;
            "")
                warn "$path_setting is unset; confirm the built-in default is under data/"
                ;;
            /*)
                fail "$path_setting is absolute ($path_value); use a path under data/ so it survives restarts"
                ;;
            *)
                warn "$path_setting does not start with data/; confirm it is inside /app/data"
                ;;
        esac
    done

    docs_value="$(env_value "$BACKEND_ENV" ENABLE_DOCS)"
    case "${docs_value:-true}" in
        false|False|FALSE)
            pass "API documentation disabled"
            ;;
        *)
            warn "ENABLE_DOCS is enabled; Swagger/ReDoc expose the public API inventory"
            ;;
    esac

    if [ -n "$DOMAIN" ]; then
        frontend_url="$(env_value "$BACKEND_ENV" FRONTEND_URL)"
        case "$frontend_url" in
            "https://$DOMAIN"|"https://$DOMAIN/")
                pass "FRONTEND_URL matches https://$DOMAIN"
                ;;
            "")
                fail "FRONTEND_URL is not set"
                ;;
            *)
                fail "FRONTEND_URL must be https://$DOMAIN (found: $frontend_url)"
                ;;
        esac

        cors_origins="$(env_value "$BACKEND_ENV" CORS_ORIGINS)"
        if [ -z "$cors_origins" ]; then
            fail "CORS_ORIGINS is not set"
        elif origin_list_contains "$cors_origins" "$DOMAIN"; then
            pass "CORS_ORIGINS includes https://$DOMAIN"
        else
            fail "CORS_ORIGINS does not include https://$DOMAIN (found: $cors_origins)"
        fi

        allowed_origins="$(env_value "$BACKEND_ENV" ALLOWED_ORIGINS)"
        if [ -z "$allowed_origins" ]; then
            fail "ALLOWED_ORIGINS is not set"
        elif origin_list_contains "$allowed_origins" "$DOMAIN"; then
            pass "ALLOWED_ORIGINS includes https://$DOMAIN"
        else
            warn "ALLOWED_ORIGINS does not include https://$DOMAIN (found: $allowed_origins)"
        fi
    fi

    allow_registration="$(env_value "$BACKEND_ENV" ALLOW_REGISTRATION)"
    require_verification="$(env_value "$BACKEND_ENV" REQUIRE_EMAIL_VERIFICATION)"
    email_enabled="$(env_value "$BACKEND_ENV" EMAIL_ENABLED)"
    case "${allow_registration:-true}" in
        false|False|FALSE)
            pass "self-service registration disabled"
            ;;
        *)
            case "${require_verification:-true}" in
                false|False|FALSE)
                    warn "self-service registration enabled without email verification; set REQUIRE_EMAIL_VERIFICATION=true and configure SMTP to require verified email"
                    ;;
                *)
                    if [ "${email_enabled:-false}" != "true" ] \
                        && [ "${email_enabled:-false}" != "True" ] \
                        && [ "${email_enabled:-false}" != "TRUE" ]; then
                        fail "ALLOW_REGISTRATION is enabled with REQUIRE_EMAIL_VERIFICATION=true but EMAIL_ENABLED is false; configure SMTP delivery or disable registration"
                    else
                        email_provider="$(env_value "$BACKEND_ENV" EMAIL_PROVIDER | tr '[:upper:]' '[:lower:]')"
                        smtp_server="$(env_value "$BACKEND_ENV" SMTP_SERVER)"
                        smtp_username="$(env_value "$BACKEND_ENV" SMTP_USERNAME)"
                        smtp_password="$(env_value "$BACKEND_ENV" SMTP_PASSWORD)"
                        email_from="$(env_value "$BACKEND_ENV" EMAIL_FROM)"
                        email_problem=""
                        provider_requires_auth=0
                        case "$email_provider" in
                            gmail|outlook|yahoo|sendgrid)
                                provider_requires_auth=1
                                ;;
                            *)
                                case "$smtp_server" in
                                    ""|*REPLACE_WITH*)
                                        email_problem="SMTP_SERVER or a known EMAIL_PROVIDER"
                                        ;;
                                esac
                                ;;
                        esac
                        email_sender="$email_from"
                        if [ -z "$email_sender" ]; then
                            email_sender="$smtp_username"
                        fi
                        case "$email_sender" in
                            ""|*REPLACE_WITH*)
                                email_problem="${email_problem:+$email_problem; }EMAIL_FROM (or SMTP_USERNAME as sender)"
                                ;;
                            *@*)
                                ;;
                            *)
                                email_problem="${email_problem:+$email_problem; }EMAIL_FROM must be an email address"
                                ;;
                        esac
                        if [ "$provider_requires_auth" -eq 1 ] \
                            || [ -n "$smtp_username" ] \
                            || [ -n "$smtp_password" ]; then
                            if [ -z "$smtp_username" ] || [ -z "$smtp_password" ]; then
                                email_problem="${email_problem:+$email_problem; }SMTP_USERNAME and SMTP_PASSWORD"
                            fi
                            case "${smtp_username}${smtp_password}" in
                                *REPLACE_WITH*)
                                    email_problem="${email_problem:+$email_problem; }SMTP credentials still contain placeholders"
                                    ;;
                            esac
                        fi
                        if [ -z "$email_problem" ]; then
                            pass "self-service registration enabled with verified email delivery configured"
                        else
                            fail "ALLOW_REGISTRATION is enabled with REQUIRE_EMAIL_VERIFICATION=true but email delivery is incomplete: $email_problem"
                        fi
                    fi
                    ;;
            esac
            ;;
    esac
fi

# ---------------------------------------------------------------------------
# Host listeners and proxy config
# ---------------------------------------------------------------------------
if command -v ss >/dev/null 2>&1; then
    listeners="$(ss -ltnH 2>/dev/null || true)"
    for port in 8000 27017 11434; do
        if printf '%s\n' "$listeners" | awk '{print $4}' | grep -Eq "[:.]${port}\$"; then
            fail "host port $port is listening; backend, MongoDB, and Ollama must not be published"
        else
            pass "host port $port is not published"
        fi
    done
    for port in 80 443; do
        if printf '%s\n' "$listeners" | awk '{print $4}' | grep -Eq "[:.]${port}\$"; then
            fail "host port $port is listening; this stack must receive traffic only through Cloudflare Tunnel"
        else
            pass "host port $port is not published"
        fi
    done
fi

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1 \
    && docker image inspect nginx:1.27-alpine >/dev/null 2>&1; then
    if docker run --rm --add-host backend:127.0.0.1 \
        -v "$COMPOSE_DIR/nginx/onyx.conf:/etc/nginx/conf.d/default.conf:ro" \
        nginx:1.27-alpine nginx -t >/dev/null 2>&1; then
        pass "nginx configuration passes nginx -t"
    else
        fail "nginx configuration failed nginx -t"
    fi
else
    warn "nginx image not cached; nginx -t is validated in CI and again during deployment"
fi

printf '\nSummary: %d failure(s), %d warning(s)\n' "$ERRORS" "$WARNINGS"
if [ "$ERRORS" -gt 0 ]; then
    exit 1
fi
