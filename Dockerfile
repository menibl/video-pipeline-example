# Video pipeline worker
# Base: Python 3.11 slim + OpenCV headless + FFmpeg
FROM python:3.11-slim

# System dependencies: FFmpeg for re-encoding, libGL stub for OpenCV headless
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies before copying source so the layer is cached
COPY src/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application source
COPY src/ .

# Runtime directories (overridable via volume mounts)
RUN mkdir -p /data/clips /data/rendered /models

# Non-root user for least-privilege operation
RUN useradd -m pipeline
RUN chown -R pipeline:pipeline /data /models /app
USER pipeline

# Required: CAMERA_ID and one of DATABASE_URL or DB_HOST+DB_NAME+DB_USER+DB_PASSWORD
# Optional: USER_ID, LOG_LEVEL, AI_MODEL_PATH
ENV LOG_LEVEL=INFO

ENTRYPOINT ["python", "main.py"]
