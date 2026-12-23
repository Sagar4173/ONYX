#!/usr/bin/env bash
#
# Tests for deploy/oracle/scripts/rollback.sh.
#
# Uses a temporary git repository and a fake docker CLI, so it needs no Docker
# or network access.
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROLLBACK="$SCRIPT_DIR/../scripts/rollback.sh"

if [ ! -f "$ROLLBACK" ]; then
    echo "ERROR: rollback.sh not found at $ROLLBACK" >&2
    exit 1
fi

TEST_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/onyx-rollback-test.XXXXXX")"
cleanup() {
    rm -rf "$TEST_ROOT"
}
trap cleanup EXIT

PROJECT="$TEST_ROOT/repo"
COMPOSE_DIR="$PROJECT/deploy/oracle"
SCRIPTS_DIR="$COMPOSE_DIR/scripts"
FAKE_BIN="$TEST_ROOT/bin"
EVENTS="$TEST_ROOT/events.log"
OUT="$TEST_ROOT/rollback.out"
PASS_COUNT=0

mkdir -p "$SCRIPTS_DIR" "$COMPOSE_DIR/nginx" "$FAKE_BIN"
cp "$ROLLBACK" "$SCRIPTS_DIR/rollback.sh"

cat > "$PROJECT/.gitignore" <<'EOF'
.env
deploy/oracle/backend.env
deploy/oracle/.state/
deploy/oracle/backups/
deploy/oracle/secrets/
EOF
printf 'services: {}\n' > "$COMPOSE_DIR/compose.yaml"
printf '# test nginx config\n' > "$COMPOSE_DIR/nginx/onyx.conf"
cat > "$SCRIPTS_DIR/preflight.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'preflight\n' >> "${EVENTS:?}"
EOF
cat > "$SCRIPTS_DIR/smoke-test.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'smoke-test\n' >> "${EVENTS:?}"
EOF
printf 'baseline\n' > "$PROJECT/drill.txt"

git -C "$PROJECT" init -q
git -C "$PROJECT" config user.name "ONYX Test"
git -C "$PROJECT" config user.email "test@example.invalid"
git -C "$PROJECT" add .
git -C "$PROJECT" commit -qm "baseline"
TARGET="$(git -C "$PROJECT" rev-parse HEAD)"

printf 'next\n' >> "$PROJECT/drill.txt"
git -C "$PROJECT" add drill.txt
git -C "$PROJECT" commit -qm "current"
CURRENT="$(git -C "$PROJECT" rev-parse HEAD)"

printf 'ONYX_IMAGE_TAG=local\n' > "$COMPOSE_DIR/.env"
printf 'MONGODB_URI=mongodb://example.invalid/onyx\n' > "$COMPOSE_DIR/backend.env"
chmod 600 "$COMPOSE_DIR/.env" "$COMPOSE_DIR/backend.env"

cat > "$FAKE_BIN/docker" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

log() {
    printf '%s\n' "$*" >> "${EVENTS:?}"
}

if [ "${1:-}" = "compose" ]; then
    shift
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --project-directory|--env-file|-f|-p|--profile)
                shift 2
                ;;
            --)
                shift
                break
                ;;
            -*)
                shift
                ;;
            *)
                break
                ;;
        esac
    done
    sub="${1:-}"
    if [ "$#" -gt 0 ]; then
        shift
    fi
    log "compose $sub $*"
    case "$sub" in
        build)
            log "compose-build commit=${ONYX_GIT_COMMIT-<unset>}"
            ;;
        ps)
            if [ "${1:-}" = "-q" ] && [ "${2:-}" = "backend" ]; then
                printf 'fake-backend\n'
            elif [ "${1:-}" = "-q" ] && [ "${2:-}" = "frontend" ]; then
                printf 'fake-frontend\n'
            fi
            ;;
        up|restart)
            ;;
        *)
            ;;
    esac
    exit 0
fi

if [ "${1:-}" = "inspect" ]; then
    shift
    fmt=""
    if [ "${1:-}" = "-f" ]; then
        fmt="${2:-}"
    fi
    case "$fmt" in
        *State.Health*) printf 'healthy\n' ;;
        *State.Running*) printf 'true\n' ;;
        *) printf 'unknown\n' ;;
    esac
    exit 0
fi

if [ "${1:-}" = "run" ]; then
    log "docker-run $*"
    exit 0
fi

echo "fake docker: unsupported command: $*" >&2
exit 1
EOF
chmod +x "$FAKE_BIN/docker"

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf 'PASS  %s\n' "$1"
}

fail() {
    printf 'FAIL  %s\n' "$1" >&2
    if [ -f "$OUT" ]; then
        printf '%s\n' '--- rollback output ---' >&2
        cat "$OUT" >&2
        printf '%s\n' '-----------------------' >&2
    fi
    exit 1
}

assert_contains() {
    local file="$1"
    local expected="$2"
    local label="$3"
    if grep -Fq -- "$expected" "$file"; then
        pass "$label"
    else
        fail "$label (missing: $expected)"
    fi
}

: > "$EVENTS"
if env PATH="$FAKE_BIN:$PATH" EVENTS="$EVENTS" \
    bash "$SCRIPTS_DIR/rollback.sh" "$TARGET" > "$OUT" 2>&1; then
    pass "rollback succeeds"
else
    fail "rollback succeeds"
fi

assert_contains "$OUT" "Rollback complete: $TARGET" \
    "rollback reports the target commit"
assert_contains "$EVENTS" "preflight" \
    "rollback runs preflight at the target checkout"
assert_contains "$EVENTS" "compose-build commit=$TARGET" \
    "rollback bakes the target commit into the image"
assert_contains "$EVENTS" "compose up -d --remove-orphans" \
    "rollback recreates the stack"
assert_contains "$EVENTS" "smoke-test" \
    "rollback runs the smoke test"

if [ "$(git -C "$PROJECT" rev-parse HEAD)" = "$TARGET" ] \
    && ! git -C "$PROJECT" symbolic-ref -q HEAD >/dev/null; then
    pass "rollback leaves the checkout detached at the target commit"
else
    fail "rollback leaves the checkout detached at the target commit"
fi

if [ "$(tr -d '\r\n' < "$COMPOSE_DIR/.state/deployed_commit")" = "$TARGET" ]; then
    pass "rollback records the deployed commit"
else
    fail "rollback records the deployed commit"
fi

if [ "$(tr -d '\r\n' < "$COMPOSE_DIR/.state/auto_deploy_failed_commit")" = "$CURRENT" ]; then
    pass "rollback blocks auto-deploy from redeploying the rolled-back commit"
else
    fail "rollback blocks auto-deploy from redeploying the rolled-back commit"
fi

if [ ! -f "$COMPOSE_DIR/.state/previous_commit" ] \
    && [ ! -f "$COMPOSE_DIR/.state/rollback_in_progress" ]; then
    pass "rollback cleans up its state markers"
else
    fail "rollback cleans up its state markers"
fi

printf '\nRollback tests passed: %s\n' "$PASS_COUNT"
