# syntax=docker/dockerfile:1.7
# SSCC API / worker / migrations image. Build from the repository root:
#   docker build -f backend/Dockerfile -t sscc-api .
# The same image runs three ways:
#   API (default CMD)  : uvicorn sscc.main:app
#   worker             : python -m sscc.worker run
#   migrations job     : alembic upgrade head

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

# ---------------------------------------------------------------- build
FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY backend/ ./
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --upgrade pip \
 && /opt/venv/bin/pip install ".[azure]"

# ---------------------------------------------------------------- runtime
FROM ${PYTHON_IMAGE} AS runtime

# Microsoft ODBC Driver 18 (Azure SQL with Entra managed-identity authentication).
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
 && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
      | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
 && echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
      > /etc/apt/sources.list.d/mssql-release.list \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
 && apt-get purge -y --auto-remove curl gnupg \
 && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 sscc \
 && useradd --system --uid 10001 --gid sscc --home-dir /app --no-create-home --shell /usr/sbin/nologin sscc

COPY --from=build /opt/venv /opt/venv
WORKDIR /app
# Source tree is needed at runtime for Alembic (alembic.ini + migrations/). Owned by root, read-only to sscc.
COPY backend/ /app/

# Fail closed: an unconfigured container refuses to start (dev auth is rejected in production).
# docker-compose / dev overrides SSCC_ENVIRONMENT=dev explicitly.
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SSCC_ENVIRONMENT=production \
    FORWARDED_ALLOW_IPS=*

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=4).status == 200 else 1)"

# FORWARDED_ALLOW_IPS=* is acceptable only because the API ingress is internal (reached via the web proxy).
CMD ["uvicorn", "sscc.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]
