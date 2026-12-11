# Multi-arch (ARM64 Ampere A1 & x86_64) lightweight realtime sync worker for OCI VM
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir httpx pywebpush

RUN useradd --create-home --shell /bin/bash worker \
    && mkdir -p /app /data \
    && chown -R worker:worker /app /data

WORKDIR /app
COPY --chown=worker:worker scripts/ /app/scripts/

USER worker

HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
    CMD python3 -c "import json, time; from pathlib import Path; p=Path('/tmp/worker_heartbeat'); assert p.exists() and (time.time()-p.stat().st_mtime) < 2400"

ENTRYPOINT ["python3", "/app/scripts/realtime_worker.py"]
