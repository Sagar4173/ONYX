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
RUN chmod 0755 /usr/local/bin/gitleaks && gitleaks version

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
