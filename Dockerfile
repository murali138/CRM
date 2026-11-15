# ==============================================================================
# Production Dockerfile for TeleCall CRM
# Lightweight, secure, multi-architecture (amd64 / arm64) Python container.
# Compatible with Render, Fly.io, Railway, Koyeb, AWS, or any Linux VPS.
# ==============================================================================

FROM python:3.11-slim

# Prevent Python from writing .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8050 \
    HOST=0.0.0.0

WORKDIR /app

# Install curl for container health checks
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

# Create dedicated non-root application user for production security
RUN useradd -m -u 1001 crmuser

# Copy application source code
COPY crm_app /app/crm_app

# Create data directory for SQLite persistence and grant ownership to crmuser
RUN mkdir -p /app/crm_app/data && \
    chown -R crmuser:crmuser /app

USER crmuser

# Expose server port (Cloud providers dynamically override via $PORT)
EXPOSE 8050

# Container healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8050}/api/health || exit 1

# Launch production server without opening browser
CMD ["python", "-u", "crm_app/app.py", "--no-browser"]
