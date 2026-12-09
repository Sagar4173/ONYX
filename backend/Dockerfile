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
