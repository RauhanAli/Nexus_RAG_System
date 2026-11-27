# Render (free web service) image for the NEXUS API.
# Build context: backend/  —  Dockerfile path: deploy/render/Dockerfile
# The ONNX models are baked into the image so a cold start doesn't re-download them.
# Migrations and the demo seed are run once against the hosted database, not on boot.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MODEL_CACHE_DIR=/models \
    STORAGE_DIR=/data/uploads \
    TASK_MODE=thread \
    ENVIRONMENT=production \
    OMP_NUM_THREADS=1 \
    PORT=10000

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN python -c "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; \
TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/models'); \
TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2', cache_dir='/models')"

RUN useradd --create-home --uid 10001 nexus \
 && mkdir -p /data/uploads \
 && chown -R nexus:nexus /models /data /app
USER nexus

EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips='*' --workers 1"]
