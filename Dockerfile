# Demo edition: ONE container that serves the API + built React frontend,
# with a pinned GGUF model and the embedding model baked into the image.
# Deployed as a Hugging Face Space (Docker SDK, free CPU Basic).
#
# Build args pin the exact artifacts so rebuilds are reproducible:
#   docker build --build-arg GGUF_REPO=... --build-arg GGUF_FILE=... -t rag-demo .
#
# Hugging Face Spaces route public traffic to port 7860 by default.

# ---------- stage 1: build the React frontend ----------
FROM node:20-alpine AS frontend_build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- stage 2: python runtime with models baked in ----------
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

# libgomp1 is required by some llama.cpp wheels; curl for the healthcheck.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

ARG GGUF_REPO=Qwen/Qwen2.5-0.5B-Instruct-GGUF
ARG GGUF_FILE=qwen2.5-0.5b-instruct-q4_k_m.gguf
ARG EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
ENV GGUF_REPO=${GGUF_REPO} \
    GGUF_FILE=${GGUF_FILE} \
    EMBEDDING_MODEL=${EMBEDDING_MODEL}

WORKDIR /app/backend

# Demo requirements include llama-cpp-python + sentence-transformers.
COPY backend/requirements.txt ./requirements.txt
COPY backend/requirements-demo.txt ./requirements-demo.txt
RUN pip install -r requirements-demo.txt

COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY scripts/download_models.py /app/scripts/download_models.py
COPY sample_docs /app/sample_docs

# Bake the pinned GGUF + embedding weights into the image (network available
# at build time; the running container never needs the internet).
RUN python /app/scripts/download_models.py

# Built frontend for single-origin serving
COPY --from=frontend_build /build/dist /app/frontend/dist

ENV DEMO_MODE=true \
    SERVE_FRONTEND=true \
    HOST=0.0.0.0 \
    PORT=7860 \
    LLM_BACKEND=llamacpp \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/data/models \
    GGUF_PATH=/app/data/models/gguf/${GGUF_FILE} \
    TRUST_PROXY_HEADERS=true

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=10s --start-period=90s --retries=3 \
  CMD curl -sf http://127.0.0.1:7860/health || exit 1

# Single uvicorn worker: SQLite allows exactly one writer.
CMD ["sh", "-c", "alembic upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port 7860 --workers 1"]
