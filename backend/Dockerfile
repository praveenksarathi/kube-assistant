FROM python:3.12-slim

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install kubeconform for manifest validation
ARG KUBECONFORM_VERSION=0.6.6
RUN curl -sSL https://github.com/yannh/kubeconform/releases/download/v${KUBECONFORM_VERSION}/kubeconform-linux-amd64.tar.gz \
    | tar xz -C /usr/local/bin kubeconform \
    && chmod +x /usr/local/bin/kubeconform

WORKDIR /app

# Copy dependency specification and install
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e .

# Copy application source
COPY app/ ./app/

# Create data directories
RUN mkdir -p /app/data/sqlite /app/data/schemas /app/workspaces

# Non-root user for security
RUN useradd -r -u 1001 -g root appuser \
    && chown -R appuser:root /app
USER appuser

EXPOSE 8000

# Health check
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -sf http://localhost:8000/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
