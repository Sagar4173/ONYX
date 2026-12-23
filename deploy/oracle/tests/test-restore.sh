#!/usr/bin/env bash
#
# Tests for deploy/oracle/scripts/restore.sh.
#
# Uses fake docker/mongosh/mongorestore/mongodump shims, so it needs no Docker
# or network access. The fake docker only forwards environment variables that
# are actually exported by restore.sh, matching `docker run -e NAME` behavior.
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
RESTORE="$SCRIPT_DIR/../scripts/restore.sh"

if [ ! -f "$RESTORE" ]; then
    echo "ERROR: restore.sh not found at $RESTORE" >&2
    exit 1
fi

TEST_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/onyx-restore-test.XXXXXX")"
cleanup() {
    rm -rf "$TEST_ROOT"
}
trap cleanup EXIT

PROJECT="$TEST_ROOT/project"
COMPOSE_DIR="$PROJECT/deploy/oracle"
SCRIPTS_DIR="$COMPOSE_DIR/scripts"
BACKUP_DIR="$COMPOSE_DIR/backups"
STATE_DIR="$COMPOSE_DIR/.state"
FAKE_BIN="$TEST_ROOT/bin"
EVENTS="$TEST_ROOT/events.log"
OUT="$TEST_ROOT/restore.out"
PASS_COUNT=0

mkdir -p "$SCRIPTS_DIR" "$BACKUP_DIR" "$STATE_DIR" "$FAKE_BIN"
cp "$RESTORE" "$SCRIPTS_DIR/restore.sh"

STAMP="20261223T120000Z"
printf 'ONYX_DOMAIN=onyx.example.test\n' > "$COMPOSE_DIR/.env"
printf 'MONGODB_URI=mongodb://user:pass@example.test/onyx\nDATABASE_NAME=onyx\n' \
    > "$COMPOSE_DIR/backend.env"
chmod 600 "$COMPOSE_DIR/.env" "$COMPOSE_DIR/backend.env"
printf 'fake atlas archive\n' | gzip -c > "$BACKUP_DIR/atlas-$STAMP.archive.gz"
(
    cd "$BACKUP_DIR"
    sha256sum "atlas-$STAMP.archive.gz" > "SHA256SUMS-$STAMP"
)

cat > "$FAKE_BIN/docker" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

FAKE_BIN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
log() {
    printf '%s\n' "$*" >> "${FAKE_EVENTS:?}"
}
join_args() {
    printf '%s' "$*"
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
    log "compose $sub $(join_args "$@")"
    case "$sub" in
        ps)
            if [ "${1:-}" = "-q" ] && [ "${2:-}" = "backend" ]; then
                printf 'fake-backend\n'
            elif [ "${1:-}" = "-q" ] && [ "${2:-}" = "frontend" ]; then
                printf 'fake-frontend\n'
            fi
            ;;
        stop|start)
            printf ' Container %s\n' "$sub"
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
    shift
    env_assign=()
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --rm|-i)
                shift
                ;;
            -e)
                name="${2:-}"
                if [ -z "$name" ]; then
                    echo "fake docker: -e requires a variable name" >&2
                    exit 1
                fi
                if [[ "$name" == *=* ]]; then
                    env_assign+=("$name")
                elif [ -n "${!name:-}" ]; then
                    env_assign+=("$name=${!name}")
                fi
                shift 2
                ;;
            -v|--add-host|--network|-p)
                shift 2
                ;;
            --*)
                shift
                ;;
            *)
                break
                ;;
        esac
    done
    if [ "$#" -eq 0 ]; then
        echo "fake docker: run requires an image" >&2
        exit 1
    fi
    image="$1"
    shift
    log "run image=$image cmd=$(join_args "$@")"

    if [ "${1:-}" = "nginx" ]; then
        log "nginx-check"
        exit 0
    fi

    if [ "${#env_assign[@]}" -gt 0 ]; then
        exec env -i \
            PATH="$FAKE_BIN_DIR:$PATH" \
            FAKE_EVENTS="$FAKE_EVENTS" \
            "${env_assign[@]}" \
            "$@"
    fi
    exec env -i \
        PATH="$FAKE_BIN_DIR:$PATH" \
        FAKE_EVENTS="$FAKE_EVENTS" \
        "$@"
fi

echo "fake docker: unsupported command: $*" >&2
exit 1
EOF
chmod +x "$FAKE_BIN/docker"

cat > "$FAKE_BIN/mongodump" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'mongodump uri_set=%s args=%s\n' \
    "$([ -n "${MONGODB_URI:-}" ] && echo yes || echo no)" "$*" >> "$FAKE_EVENTS"
printf 'fake pre-restore atlas dump\n'
EOF

cat > "$FAKE_BIN/mongorestore" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
cat > /dev/null
printf 'mongorestore db=%s args=%s\n' "${DATABASE_NAME-<unset>}" "$*" >> "$FAKE_EVENTS"
if [ "${DATABASE_NAME:-}" != "onyx" ]; then
    echo "fake mongorestore: DATABASE_NAME was not forwarded" >&2
    exit 1
fi
case " $* " in
    *" --nsInclude=onyx.* "*) ;;
    *)
        echo "fake mongorestore: expected --nsInclude=onyx.*, got: $*" >&2
        exit 1
        ;;
esac
EOF

cat > "$FAKE_BIN/mongosh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf 'mongosh db=%s args=%s\n' "${DATABASE_NAME-<unset>}" "$*" >> "$FAKE_EVENTS"
if [ -z "${DATABASE_NAME:-}" ]; then
    echo "MongoshInvalidInputError: [COMMON-10001] Missing required argument at position 0 (Database.getSiblingDB)" >&2
    exit 1
fi
if [ -f "${FAKE_EVENTS:?}.fail-mongosh" ]; then
    echo "fake mongosh: simulated connection failure" >&2
    exit 1
fi
printf '27\n'
EOF
chmod +x "$FAKE_BIN/mongodump" "$FAKE_BIN/mongorestore" "$FAKE_BIN/mongosh"

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf 'PASS  %s\n' "$1"
}

fail() {
    printf 'FAIL  %s\n' "$1" >&2
    if [ -f "$OUT" ]; then
        printf '%s\n' '--- restore output ---' >&2
        cat "$OUT" >&2
        printf '%s\n' '----------------------' >&2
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

run_restore() {
    env \
        PATH="$FAKE_BIN:$PATH" \
        FAKE_EVENTS="$EVENTS" \
        ONYX_RESTORE_YES=1 \
        bash "$SCRIPTS_DIR/restore.sh" "$@"
}

: > "$EVENTS"
if run_restore atlas "$STAMP" > "$OUT" 2>&1; then
    pass "atlas restore succeeds with exported DATABASE_NAME"
else
    fail "atlas restore succeeds with exported DATABASE_NAME"
fi
assert_contains "$OUT" "Atlas restore verification: 27 collection(s) present." \
    "atlas restore reports verified collection count"
assert_contains "$EVENTS" "mongodump uri_set=yes" \
    "mongodump receives MONGODB_URI"
assert_contains "$EVENTS" "mongorestore db=onyx" \
    "mongorestore receives DATABASE_NAME"
assert_contains "$EVENTS" "--nsInclude=onyx.*" \
    "mongorestore filters to the configured database"
assert_contains "$EVENTS" "mongosh db=onyx" \
    "verification mongosh receives DATABASE_NAME"
assert_contains "$EVENTS" "compose stop backend" \
    "atlas restore stops the backend"
assert_contains "$EVENTS" "compose start backend" \
    "successful restore starts the backend"

: > "$EVENTS"
rm -f "$OUT" "$EVENTS.fail-mongosh"
touch "$EVENTS.fail-mongosh"
if run_restore atlas "$STAMP" > "$OUT" 2>&1; then
    fail "failed Atlas verification fails the restore"
else
    pass "failed Atlas verification fails the restore"
fi
rm -f "$EVENTS.fail-mongosh"
assert_contains "$OUT" "ERROR: Atlas restore verification command failed." \
    "failed verification reports an explicit error"
assert_contains "$OUT" "Restarting backend after failure" \
    "failed verification restarts the backend"
assert_contains "$EVENTS" "compose start backend" \
    "failed restore attempts to start the backend"

printf '\nRestore tests passed: %s\n' "$PASS_COUNT"
