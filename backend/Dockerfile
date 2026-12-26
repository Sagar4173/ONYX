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

# Checkov is installed in an isolated virtualenv. Its dependency ranges
# conflict with the backend requirements, so it must not share site-packages.
# Pin the version and verify the CLI starts before it enters the image.
FROM python:3.13-slim AS checkov

ARG CHECKOV_VERSION=3.4.15
RUN python -m venv /opt/checkov && \
    /opt/checkov/bin/pip install --no-cache-dir --disable-pip-version-check \
        "checkov==${CHECKOV_VERSION}" && \
    /opt/checkov/bin/checkov --version

# CodeQL CLI bundle. Pin the release and verify the architecture checksum
# before extraction. The bundle contains the CLI, extractors, and query packs.
FROM alpine:3.20 AS codeql

ARG CODEQL_VERSION=2.27.7
ARG TARGETARCH=amd64
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    case "$TARGETARCH" in \
        amd64) \
            CQ_ASSET="codeql-bundle-linux64.tar.gz"; \
            CQ_SHA256="3305b7323394d5a0e31b1804bdb6869ecb79417d14b8a7d1ae66e5fdc347ff60" ;; \
        arm64) \
            CQ_ASSET="codeql-bundle-linux-arm64.tar.gz"; \
            CQ_SHA256="aaee40ab6b257c31016322b850a069936075b45f3819c62efca9863df5e4203f" ;; \
        *) echo "unsupported TARGETARCH: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    wget -qO "$CQ_ASSET" "https://github.com/github/codeql-action/releases/download/codeql-bundle-v${CODEQL_VERSION}/${CQ_ASSET}"; \
    echo "${CQ_SHA256}  ${CQ_ASSET}" | sha256sum -c -; \
    tar -xzf "$CQ_ASSET" -C /opt; \
    rm -f "$CQ_ASSET"; \
    # The archive preserves an upstream non-root UID and mode-0600 precompiled
    # query caches; make the bundle readable by the runtime user so CodeQL can
    # reuse them instead of recompiling every query from source.
    chown -R root:root /opt/codeql; \
    chmod -R a+rX /opt/codeql; \
    test -x /opt/codeql/codeql

# Lynis is a POSIX shell host auditor. Install its full tree under
# /usr/local/lynis so it resolves include/, db/, and plugins/ independently of
# the caller's working directory.
FROM alpine:3.20 AS lynis

ARG LYNIS_VERSION=3.1.7
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    cd /tmp; \
    LYNIS_ASSET="lynis-${LYNIS_VERSION}.tar.gz"; \
    wget -qO "$LYNIS_ASSET" "https://github.com/CISOfy/lynis/archive/refs/tags/${LYNIS_VERSION}.tar.gz"; \
    echo "48d829d0dc2c583a3e838cc09a7190b69a3af844bcb913c7cf9c0226b04b95c5  ${LYNIS_ASSET}" | sha256sum -c -; \
    tar -xzf "$LYNIS_ASSET"; \
    mv "lynis-${LYNIS_VERSION}" /opt/lynis; \
    chmod -R go-w /opt/lynis; \
    chmod 0755 /opt/lynis/lynis

# Nuclei scanner binary and pinned community templates. Templates are baked
# into the image so scans do not download code at runtime.
FROM alpine:3.20 AS nuclei

ARG NUCLEI_VERSION=3.11.1
ARG TARGETARCH=amd64
RUN set -eux; \
    apk add --no-cache ca-certificates unzip wget; \
    case "$TARGETARCH" in \
        amd64) \
            NA_ASSET="nuclei_${NUCLEI_VERSION}_linux_amd64.zip"; \
            NA_SHA256="ea63d4ae232808cd7c6bc00d0142428e231fab59dae01042246097d195835ab6" ;; \
        arm64) \
            NA_ASSET="nuclei_${NUCLEI_VERSION}_linux_arm64.zip"; \
            NA_SHA256="8044e3d9768ba0a744b2872c1a87e813006f013da97ca9f50f7661a4203bec07" ;; \
        *) echo "unsupported TARGETARCH: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    cd /tmp; \
    wget -qO "$NA_ASSET" "https://github.com/projectdiscovery/nuclei/releases/download/v${NUCLEI_VERSION}/${NA_ASSET}"; \
    echo "${NA_SHA256}  ${NA_ASSET}" | sha256sum -c -; \
    unzip -q "$NA_ASSET" nuclei; \
    chmod 0755 nuclei; \
    ./nuclei -version

FROM alpine:3.20 AS nuclei-templates

ARG NUCLEI_TEMPLATES_VERSION=10.5.4
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    cd /tmp; \
    wget -qO templates.tar.gz "https://codeload.github.com/projectdiscovery/nuclei-templates/tar.gz/refs/tags/v${NUCLEI_TEMPLATES_VERSION}"; \
    echo "403b5f3f23386ff59f044f374206125f75d8f777af844c53af12e498a8dc88e2  templates.tar.gz" | sha256sum -c -; \
    mkdir -p /opt/nuclei-templates; \
    tar -xzf templates.tar.gz --strip-components=1 -C /opt/nuclei-templates; \
    chmod -R go-w /opt/nuclei-templates; \
    test -d /opt/nuclei-templates/http

# OWASP ZAP. Pin the release, verify the checksum, and bundle the headless
# runtime in the runner so zap.sh can be used as a DAST daemon.
FROM alpine:3.20 AS zap

ARG ZAP_VERSION=2.17.1
RUN set -eux; \
    apk add --no-cache ca-certificates wget; \
    cd /opt; \
    ZAP_ASSET="ZAP_${ZAP_VERSION}_Linux.tar.gz"; \
    wget -qO "$ZAP_ASSET" "https://github.com/zaproxy/zaproxy/releases/download/v${ZAP_VERSION}/${ZAP_ASSET}"; \
    echo "422ef5424c291a6ed7154894e83df3f4e6fbad511465c0ceaf0fc47b0eb24a58  ${ZAP_ASSET}" | sha256sum -c -; \
    tar -xzf "$ZAP_ASSET"; \
    rm -f "$ZAP_ASSET"; \
    mv "ZAP_${ZAP_VERSION}" /opt/zap; \
    chmod -R go-w /opt/zap; \
    test -x /opt/zap/zap.sh

FROM python:3.13-slim AS runner

# Baked at build time so /health can report which release is actually live.
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT}

WORKDIR /app

ENV NUCLEI_TEMPLATES_DIR=/opt/nuclei-templates

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git openjdk-21-jre-headless procps && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY . .

COPY --from=gitleaks /tmp/gitleaks /usr/local/bin/gitleaks
COPY --from=trivy /tmp/trivy /usr/local/bin/trivy
COPY --from=sops /tmp/sops /usr/local/bin/sops
COPY --from=checkov /opt/checkov /opt/checkov
COPY --from=codeql /opt/codeql /opt/codeql
COPY --from=lynis /opt/lynis /usr/local/lynis
COPY --from=nuclei /tmp/nuclei /usr/local/bin/nuclei
COPY --from=nuclei-templates /opt/nuclei-templates /opt/nuclei-templates
COPY --from=zap /opt/zap /opt/zap

RUN ln -sf /opt/checkov/bin/checkov /usr/local/bin/checkov && \
    ln -sf /opt/codeql/codeql /usr/local/bin/codeql && \
    ln -sf /usr/local/lynis/lynis /usr/local/bin/lynis && \
    ln -sf /opt/zap/zap.sh /usr/local/bin/zap.sh

RUN groupadd --gid 10001 onyx && \
    useradd --uid 10001 --gid onyx --home-dir /app --shell /usr/sbin/nologin onyx && \
    if [ -d /etc/cron.daily ]; then chmod 0700 /etc/cron.daily; fi && \
    mkdir -p /app/data /app/logs /app/.local /app/.ZAP && \
    printf '%s\n' '-Xmx1024m' > /app/.ZAP/.ZAP_JVM.properties && \
    chown -R onyx:onyx /app

ENV HOME=/app \
    PATH=/app/.local/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1

USER onyx

# Prove every bundled scanner starts as the runtime user, with a disposable
# HOME, before the image can be published. Leave the runtime filesystem free
# of caches produced by these smoke checks; ZAP's heap cap stays.
RUN set -eux; \
    tmp_home="$(mktemp -d)"; \
    mkdir -p "$tmp_home/.ZAP"; \
    cp /app/.ZAP/.ZAP_JVM.properties "$tmp_home/.ZAP/.ZAP_JVM.properties"; \
    export HOME="$tmp_home"; \
    checkov --version; \
    codeql version; \
    test -n "$(find /opt/codeql/qlpacks -path '*/.codeql/precompiled/*.bytes.qlx' -readable -print -quit)"; \
    codeql resolve queries codeql/python-queries:codeql-suites/python-security-and-quality.qls > /dev/null; \
    lynis --version; \
    nuclei -version; \
    nuclei -tl > /dev/null; \
    zap.sh -version; \
    rm -rf "$tmp_home"; \
    rm -rf /app/.cache /app/.config /app/.java; \
    find /app/.ZAP -mindepth 1 -maxdepth 1 ! -name .ZAP_JVM.properties -exec rm -rf {} +

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=10 \
    CMD python -c "import json, urllib.request; data = json.load(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5)); raise SystemExit(0 if data.get('status') == 'healthy' else 1)"

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "info", "--no-access-log"]
