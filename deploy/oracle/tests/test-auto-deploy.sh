#!/usr/bin/env bash
#
# Tests for deploy/oracle/scripts/auto-deploy.sh.
#
# Uses a temporary bare repository as origin and a fake deploy script, so it
# needs no Docker, network access, or production checkout.
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
AUTO_DEPLOY="$SCRIPT_DIR/../scripts/auto-deploy.sh"

if [ ! -f "$AUTO_DEPLOY" ]; then
    echo "ERROR: auto-deploy.sh not found at $AUTO_DEPLOY" >&2
    exit 1
fi

TEST_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/onyx-autodeploy-test.XXXXXX")"
cleanup() {
    rm -rf "$TEST_ROOT"
}
trap cleanup EXIT

UPSTREAM="$TEST_ROOT/upstream.git"
REPO="$TEST_ROOT/repo"
STATE="$TEST_ROOT/state"
DEPLOY_LOG="$TEST_ROOT/deploy-calls"
DEPLOY_MODE="$TEST_ROOT/deploy-mode"

PASS_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf 'PASS  %s\n' "$1"
}

fail() {
    printf 'FAIL  %s\n' "$1" >&2
    if [ -f "$TEST_ROOT/output.log" ]; then
        printf '%s\n' '--- last auto-deploy output ---' >&2
        cat "$TEST_ROOT/output.log" >&2
        printf '%s\n' '-------------------------------' >&2
    fi
    exit 1
}

assert_eq() {
    local expected="$1"
    local actual="$2"
    local label="$3"
    if [ "$expected" != "$actual" ]; then
        fail "$label (expected '$expected', got '$actual')"
    fi
}

assert_status() {
    local expected="$1"
    local actual=""
    actual="$(status_value state)"
    assert_eq "$expected" "$actual" "status state"
}

status_value() {
    local key="$1"
    if [ -f "$STATE/auto_deploy_status" ]; then
        grep -m1 "^${key}=" "$STATE/auto_deploy_status" | cut -d= -f2- || true
    fi
}

deploy_calls() {
    if [ -f "$DEPLOY_LOG" ]; then
        wc -l < "$DEPLOY_LOG" | tr -d ' '
    else
        echo 0
    fi
}

run_auto() {
    local rc=0
    set +e
    ONYX_AUTODEPLOY_PROJECT_DIR="$REPO" \
    ONYX_AUTODEPLOY_STATE_DIR="$STATE" \
    ONYX_AUTODEPLOY_DEPLOY_SCRIPT="$TEST_ROOT/fake-deploy.sh" \
    TEST_DEPLOY_LOG="$DEPLOY_LOG" \
    TEST_DEPLOY_MODE="$DEPLOY_MODE" \
    bash "$AUTO_DEPLOY" "$@" > "$TEST_ROOT/output.log" 2>&1
    rc=$?
    set -e
    echo "$rc"
}

commit_file() {
    local message="$1"
    local file="$2"
    local content="$3"
    printf '%s\n' "$content" >> "$REPO/$file"
    git -C "$REPO" add "$file"
    git -C "$REPO" commit --quiet -m "$message"
    git -C "$REPO" rev-parse HEAD
}

push_release() {
    git -C "$REPO" push --quiet origin "HEAD:refs/heads/master" "HEAD:refs/heads/production"
}

git -c init.defaultBranch=master init --quiet --bare "$UPSTREAM"
git -c init.defaultBranch=master init --quiet "$REPO"
git -C "$REPO" config user.name "Auto Deploy Test"
git -C "$REPO" config user.email "auto-deploy-test@example.com"
git -C "$REPO" remote add origin "$UPSTREAM"

cat > "$TEST_ROOT/fake-deploy.sh" <<'FAKE'
#!/usr/bin/env bash
set -euo pipefail
printf 'deploy %s\n' "$(git -C "$ONYX_AUTODEPLOY_PROJECT_DIR" rev-parse HEAD)" >> "$TEST_DEPLOY_LOG"
mode="$(cat "$TEST_DEPLOY_MODE" 2>/dev/null || echo success)"
case "$mode" in
    success)
        git -C "$ONYX_AUTODEPLOY_PROJECT_DIR" rev-parse HEAD \
            > "$ONYX_AUTODEPLOY_STATE_DIR/deployed_commit"
        ;;
    fail)
        exit 7
        ;;
    busy)
        exit 75
        ;;
    *)
        echo "unknown fake deploy mode: $mode" >&2
        exit 1
        ;;
esac
FAKE

# ---------------------------------------------------------------------------
# 1. Nothing promoted yet.
# ---------------------------------------------------------------------------
FIRST="$(commit_file "first" README.md "first")"
git -C "$REPO" push --quiet origin "HEAD:refs/heads/master"

assert_eq "0" "$(run_auto)" "no production branch exits 0"
assert_status "idle"
assert_eq "0" "$(deploy_calls)" "no production branch does not deploy"
pass "idle until CI creates the production branch"

# ---------------------------------------------------------------------------
# 2. First promoted commit deploys.
# ---------------------------------------------------------------------------
push_release
assert_eq "0" "$(run_auto)" "first deploy exits 0"
assert_status "deployed"
assert_eq "$FIRST" "$(status_value target)" "status records first target"
assert_eq "1" "$(deploy_calls)" "first deploy calls deploy.sh once"
assert_eq "$FIRST" "$(cat "$STATE/deployed_commit")" "deployed_commit is written"
pass "promoted commit deploys once"

# ---------------------------------------------------------------------------
# 3. Re-running the same promotion is a no-op.
# ---------------------------------------------------------------------------
assert_eq "0" "$(run_auto)" "same commit exits 0"
assert_status "current"
assert_eq "1" "$(deploy_calls)" "same commit does not redeploy"
pass "unchanged production is a no-op"

# ---------------------------------------------------------------------------
# 4. A failed deploy is recorded and not retried.
# ---------------------------------------------------------------------------
SECOND="$(commit_file "second" README.md "second")"
push_release
printf 'fail\n' > "$DEPLOY_MODE"

assert_eq "7" "$(run_auto)" "failed deploy propagates exit code"
assert_status "failed"
assert_eq "$SECOND" "$(cat "$STATE/auto_deploy_failed_commit")" "failed commit is recorded"

assert_eq "0" "$(run_auto)" "failed commit is skipped"
assert_status "skipped"
assert_eq "2" "$(deploy_calls)" "failed commit is not retried"
pass "failed commit is recorded and skipped"

# ---------------------------------------------------------------------------
# 5. --clear-failure allows an explicit retry.
# ---------------------------------------------------------------------------
assert_eq "0" "$(run_auto --clear-failure)" "--clear-failure exits 0"
[ ! -f "$STATE/auto_deploy_failed_commit" ] || fail "marker not cleared"
printf 'success\n' > "$DEPLOY_MODE"

assert_eq "0" "$(run_auto)" "retry after clear succeeds"
assert_status "deployed"
assert_eq "3" "$(deploy_calls)" "retry calls deploy.sh once"
assert_eq "$SECOND" "$(cat "$STATE/deployed_commit")" "deployed_commit advances"
pass "--clear-failure retries a recorded commit"

# ---------------------------------------------------------------------------
# 6. A newer promotion deploys and clears the old failure marker.
# ---------------------------------------------------------------------------
THIRD="$(commit_file "third" README.md "third")"
push_release

assert_eq "0" "$(run_auto)" "newer commit deploys"
assert_status "deployed"
assert_eq "$THIRD" "$(status_value target)" "status records newer target"
[ ! -f "$STATE/auto_deploy_failed_commit" ] || fail "old marker still present"
pass "newer promotion clears a stale failure marker"

# ---------------------------------------------------------------------------
# 7. A busy deploy lock is retried later, not marked failed.
# ---------------------------------------------------------------------------
FOURTH="$(commit_file "fourth" README.md "fourth")"
push_release
printf 'busy\n' > "$DEPLOY_MODE"

assert_eq "0" "$(run_auto)" "busy lock exits 0"
assert_status "busy"
[ ! -f "$STATE/auto_deploy_failed_commit" ] || fail "busy lock marked commit failed"

printf 'success\n' > "$DEPLOY_MODE"
assert_eq "0" "$(run_auto)" "retry after busy succeeds"
assert_status "deployed"
assert_eq "$FOURTH" "$(cat "$STATE/deployed_commit")" "busy retry deploys the target"
pass "busy lock is retried"

# ---------------------------------------------------------------------------
# 8. A dirty worktree blocks deployment.
# ---------------------------------------------------------------------------
printf 'dirty\n' >> "$REPO/README.md"
assert_eq "1" "$(run_auto)" "dirty worktree exits 1"
assert_status "blocked"
assert_eq "dirty-worktree" "$(status_value reason)" "dirty worktree reason"
git -C "$REPO" checkout -- README.md
pass "dirty worktree blocks deployment"

# ---------------------------------------------------------------------------
# 9. Production cannot move backwards.
# ---------------------------------------------------------------------------
git -C "$REPO" push --quiet --force origin "$THIRD:refs/heads/production"

assert_eq "1" "$(run_auto)" "downgrade exits 1"
assert_status "blocked"
assert_eq "not-a-forward-update" "$(status_value reason)" "downgrade reason"
pass "production cannot move backwards"

# ---------------------------------------------------------------------------
# 10. Production cannot point at a commit outside master.
# ---------------------------------------------------------------------------
git -C "$REPO" checkout --quiet --detach "$THIRD"
ROGUE="$(commit_file "rogue" README.md "rogue")"
git -C "$REPO" push --quiet --force origin "$ROGUE:refs/heads/production"

assert_eq "1" "$(run_auto)" "off-master promotion exits 1"
assert_status "blocked"
assert_eq "not-on-master" "$(status_value reason)" "off-master reason"
pass "production must stay on master"

printf '\nSummary: %d checks passed\n' "$PASS_COUNT"
