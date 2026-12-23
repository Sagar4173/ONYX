FROM python:3.13-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    git gcc && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Semgrep is pinned and baked into the image instead of being installed at
# request time. Runtime pip installs would execute unpinned code as the
# application user.
ARG SEMGREP_VERSION=1.182.1
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir "semgrep==${SEMGREP_VERSION}"

# Gitleaks is a static Go binary. Pin the version and verify the release
# checksum before it enters the image so a compromised asset cannot slip in.
FROM alpine:3.20 AS gitleaks

ARG GITLEAKS_VERSION=8.30.1
ARG TARGETARCH=amd64
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    case "$TARGETARCH" in \
        amd64) GL_ARCH=x64 ;; \
        arm64) GL_ARCH=arm64 ;; \
        *) echo "unsupported TARGETARCH: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    asset="gitleaks_${GITLEAKS_VERSION}_linux_${GL_ARCH}.tar.gz"; \
    base="https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}"; \
    wget -qO "$asset" "$base/$asset"; \
    wget -qO checksums.txt "$base/gitleaks_${GITLEAKS_VERSION}_checksums.txt"; \
    grep "  ${asset}\$" checksums.txt | sha256sum -c -; \
    tar -xzf "$asset" gitleaks; \
    ./gitleaks version

# Trivy is a static Go binary. Pin the release and verify the architecture
# checksum before it enters the image.
FROM alpine:3.20 AS trivy

ARG TRIVY_VERSION=0.77.0
ARG TARGETARCH=amd64
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    case "$TARGETARCH" in \
        amd64) \
            TV_ASSET="trivy_${TRIVY_VERSION}_Linux-64bit.tar.gz"; \
            TV_SHA256="c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6" ;; \
        arm64) \
            TV_ASSET="trivy_${TRIVY_VERSION}_Linux-ARM64.tar.gz"; \
            TV_SHA256="fd74c0251b136a68532f1cdbe38c3a52c2da1b4f11b0b81f643babfbc36ca595" ;; \
        *) echo "unsupported TARGETARCH: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    base="https://github.com/aquasecurity/trivy/releases/download/v${TRIVY_VERSION}"; \
    wget -qO "$TV_ASSET" "$base/$TV_ASSET"; \
    echo "${TV_SHA256}  ${TV_ASSET}" | sha256sum -c -; \
    tar -xzf "$TV_ASSET" trivy; \
    ./trivy --version

# SOPS is a static Go binary. Pin the release and verify the architecture
# checksum before it enters the image.
FROM alpine:3.20 AS sops

ARG SOPS_VERSION=3.13.3
ARG TARGETARCH=amd64
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    case "$TARGETARCH" in \
        amd64) \
            SOPS_ASSET="sops-v${SOPS_VERSION}.linux.amd64"; \
            SOPS_SHA256="e5bec3346a873ae91d871550f3e698c1aad962aff462a080e40f25fde17fef6b" ;; \
        arm64) \
            SOPS_ASSET="sops-v${SOPS_VERSION}.linux.arm64"; \
            SOPS_SHA256="53b0abacd38ef1b12a66d6c100956691b9cefce018d91f81e73ddf7438b94d77" ;; \
        *) echo "unsupported TARGETARCH: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    base="https://github.com/getsops/sops/releases/download/v${SOPS_VERSION}"; \
    wget -qO "$SOPS_ASSET" "$base/$SOPS_ASSET"; \
    echo "${SOPS_SHA256}  ${SOPS_ASSET}" | sha256sum -c -; \
    chmod 0755 "$SOPS_ASSET"; \
    mv "$SOPS_ASSET" /tmp/sops; \
    ./sops --version

FROM python:3.13-slim AS runner

# Baked at build time so /health can report which release is actually live.
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT}

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    git && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY . .

COPY --from=gitleaks /tmp/gitleaks /usr/local/bin/gitleaks
COPY --from=trivy /tmp/trivy /usr/local/bin/trivy
COPY --from=sops /tmp/sops /usr/local/bin/sops
RUN chmod 0755 /usr/local/bin/gitleaks /usr/local/bin/trivy /usr/local/bin/sops && \
    gitleaks version && \
    trivy --version && \
    sops --version

RUN groupadd --gid 10001 onyx && \
    useradd --uid 10001 --gid onyx --home-dir /app --shell /usr/sbin/nologin onyx && \
    mkdir -p /app/data /app/logs /app/.local && \
    chown -R onyx:onyx /app

ENV HOME=/app \
    PATH=/app/.local/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1

USER onyx

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "info", "--no-access-log"]
