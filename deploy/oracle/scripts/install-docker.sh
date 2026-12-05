#!/usr/bin/env bash
#
# Install Docker Engine and the Compose plugin on Ubuntu/Debian (arm64 or
# amd64). Run from the repository on the Oracle host:
#
#   sudo bash deploy/oracle/scripts/install-docker.sh
#
# The script is idempotent: rerunning it upgrades the installed packages.
#
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    SCRIPT_PATH="$(cd -- "$(dirname -- "$0")" && pwd)/$(basename -- "$0")"
    exec sudo -E bash "$SCRIPT_PATH" "$@"
fi

if [ ! -r /etc/os-release ]; then
    echo "ERROR: /etc/os-release is missing; this script supports Ubuntu/Debian only." >&2
    exit 1
fi

# shellcheck disable=SC1091
. /etc/os-release

case "${ID:-}" in
    ubuntu|debian)
        ;;
    *)
        echo "ERROR: unsupported distribution '${ID:-unknown}'." >&2
        echo "Use Ubuntu 24.04 (recommended) or Debian 12 on the Oracle instance." >&2
        exit 1
        ;;
esac

CODENAME="${VERSION_CODENAME:-}"
if [ -z "$CODENAME" ]; then
    echo "ERROR: VERSION_CODENAME is missing from /etc/os-release." >&2
    exit 1
fi

ARCH="$(dpkg --print-architecture)"
case "$ARCH" in
    arm64|amd64)
        ;;
    *)
        echo "ERROR: unsupported architecture '$ARCH'." >&2
        exit 1
        ;;
esac

export DEBIAN_FRONTEND=noninteractive

echo "Installing Docker for ${ID} ${CODENAME} (${ARCH})..."

apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg

install -m 0755 -d /etc/apt/keyrings
curl -fsSL --proto '=https' --tlsv1.2 "https://download.docker.com/linux/${ID}/gpg" \
    | gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
chmod a+r /etc/apt/keyrings/docker.gpg

cat > /etc/apt/sources.list.d/docker.list <<EOF
deb [arch=${ARCH} signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/${ID} ${CODENAME} stable
EOF

apt-get update
apt-get install -y --no-install-recommends \
    docker-ce \
    docker-ce-cli \
    containerd.io \
    docker-buildx-plugin \
    docker-compose-plugin

systemctl enable --now docker

TARGET_USER="${SUDO_USER:-}"
if [ -n "$TARGET_USER" ] && [ "$TARGET_USER" != "root" ]; then
    if getent group docker >/dev/null 2>&1; then
        usermod -aG docker "$TARGET_USER"
        echo
        echo "Added '$TARGET_USER' to the docker group."
        echo "Log out and back in (or run 'newgrp docker') before deploying."
    fi
else
    echo
    echo "Run Docker as a non-root deployment user in the docker group."
fi

echo
docker --version
docker compose version
echo
echo "Docker installation complete."
