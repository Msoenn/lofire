FROM python:3.12-slim

# Apply Debian security updates in the base image (libssl3t64, libzstd1 etc.).
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY lofire_bridge ./lofire_bridge

RUN pip install --no-cache-dir . \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin lofire

USER lofire

CMD ["lofire-bridge"]
