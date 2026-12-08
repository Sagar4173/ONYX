#!/usr/bin/env bash
#
# Install and enable the ONYX auto-deploy timer.
#
# Run from the deployment checkout with sudo:
#   sudo bash deploy/oracle/scripts/install-autodeploy.sh
#
# Set ONYX_AUTODEPLOY_USER to override the deployment user (default: the
# invoking sudo user, falling back to "ubuntu").
#
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="$(cd -- "$COMPOSE_DIR/../.." && pwd)"
SYSTEMD_SOURCE_DIR="$COMPOSE_DIR/systemd"
SYSTEMD_TARGET_DIR="/etc/systemd/system"

if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: run this installer with sudo." >&2
    exit 1
fi

DEPLOY_USER="${ONYX_AUTODEPLOY_USER:-${SUDO_USER:-ubuntu}}"
if [ "$DEPLOY_USER" = "root" ]; then
    echo "ERROR: auto-deploy must run as the deployment user, not root." >&2
    exit 1
fi
if ! id -u "$DEPLOY_USER" >/dev/null 2>&1; then
    echo "ERROR: deployment user does not exist: $DEPLOY_USER" >&2
    exit 1
fi

for required in \
    "$COMPOSE_DIR/.env" \
    "$COMPOSE_DIR/backend.env" \
    "$SCRIPT_DIR/auto-deploy.sh" \
    "$SYSTEMD_SOURCE_DIR/onyx-autodeploy.service" \
    "$SYSTEMD_SOURCE_DIR/onyx-autodeploy.timer"; do
    if [ ! -f "$required" ]; then
        echo "ERROR: required file is missing: $required" >&2
        exit 1
    fi
done

case "$PROJECT_DIR:$DEPLOY_USER" in
    *"|"*)
        echo "ERROR: the project path or user name contains '|', which this installer cannot template." >&2
        exit 1
        ;;
esac

REPO_OWNER="$(stat -c '%U' "$PROJECT_DIR" 2>/dev/null || echo unknown)"
if [ "$REPO_OWNER" != "$DEPLOY_USER" ]; then
    echo "WARN: $PROJECT_DIR is owned by $REPO_OWNER; Git operations may fail as $DEPLOY_USER." >&2
fi

if ! git -C "$PROJECT_DIR" remote get-url origin >/dev/null 2>&1; then
    echo "ERROR: $PROJECT_DIR has no origin remote." >&2
    exit 1
fi

install -d -m 0755 "$SYSTEMD_TARGET_DIR"

sed \
    -e "s|__ONYX_USER__|$DEPLOY_USER|g" \
    -e "s|__ONYX_PROJECT_DIR__|$PROJECT_DIR|g" \
    "$SYSTEMD_SOURCE_DIR/onyx-autodeploy.service" \
    > "$SYSTEMD_TARGET_DIR/onyx-autodeploy.service"
install -m 0644 "$SYSTEMD_SOURCE_DIR/onyx-autodeploy.timer" \
    "$SYSTEMD_TARGET_DIR/onyx-autodeploy.timer"
chmod 0644 "$SYSTEMD_TARGET_DIR/onyx-autodeploy.service"

systemctl daemon-reload
systemctl enable --now onyx-autodeploy.timer

# Start the first check in the background so this installer returns promptly.
# It is a no-op until CI creates the production branch.
systemctl start --no-block onyx-autodeploy.service || true

echo
echo "ONYX auto-deploy is enabled."
echo "  timer:   systemctl status onyx-autodeploy.timer"
echo "  logs:    journalctl -u onyx-autodeploy.service -f"
echo "  status:  cat $COMPOSE_DIR/.state/auto_deploy_status"
echo "  pause:   sudo systemctl stop onyx-autodeploy.timer"
echo "  resume:  sudo systemctl start onyx-autodeploy.timer"
echo "  retry:   bash $SCRIPT_DIR/auto-deploy.sh --clear-failure"
echo
echo "The timer deploys origin/production, which CI updates only after every"
echo "CI job passes. Pushes to master do not deploy until CI finishes."
