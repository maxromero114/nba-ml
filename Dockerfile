FROM python:3.12-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy source
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY scripts/ ./scripts/

# Create artifact dirs
RUN mkdir -p backend/ml_artifacts backend/cache_store

# Copy pre-trained ML artifacts if they exist (built into image)
# If not present, the app runs in statistical-only mode until trained

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Railway sets PORT env var; default to 8000
CMD uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}
