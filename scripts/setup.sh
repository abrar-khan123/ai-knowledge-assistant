#!/usr/bin/env bash
# Local edition setup: creates the venv, installs dependencies, prepares .env
# and pre-downloads model weights so the machine can go offline afterwards.
#
# Usage:  bash scripts/setup.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$REPO_DIR/backend"

echo "== Enterprise AI Knowledge Assistant - local setup =="

# 1. Python venv + dependencies
python3 -m venv "$REPO_DIR/.venv" 2>/dev/null || true
source "$REPO_DIR/.venv/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet -r "$BACKEND_DIR/requirements.txt"

# 2. .env
if [ ! -f "$BACKEND_DIR/.env" ]; then
  cp "$REPO_DIR/.env.example" "$BACKEND_DIR/.env"
  SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
  sed -i.bak "s|JWT_SECRET=change-me-generate-a-long-random-string|JWT_SECRET=$SECRET|" "$BACKEND_DIR/.env" && rm -f "$BACKEND_DIR/.env.bak"
  echo "Created backend/.env (JWT_SECRET generated)."
fi

# 3. Embedding weights (pre-download into ./data/models)
echo "Downloading embedding model (bge-small-en-v1.5) into data/models..."
pip install --quiet sentence-transformers
DATA_DIR="$BACKEND_DIR/data" SENTENCE_TRANSFORMERS_HOME="$BACKEND_DIR/data/models" \
  python3 - <<'PY'
from sentence_transformers import SentenceTransformer
m = SentenceTransformer("BAAI/bge-small-en-v1.5")
print("embedding model ready, dim =", m.get_sentence_embedding_dimension())
PY

# 4. Ollama model
if command -v ollama >/dev/null 2>&1; then
  MODEL=$(grep -E '^LLM_MODEL=' "$BACKEND_DIR/.env" | cut -d= -f2 || true)
  MODEL=${MODEL:-llama3.2:3b}
  echo "Pulling Ollama model: $MODEL (verify the tag at https://ollama.com/library)"
  ollama pull "$MODEL"
else
  echo "Ollama not found. Install it from https://ollama.com then run:"
  echo "  ollama pull llama3.2:3b"
fi

# 5. Frontend build (optional but recommended)
if command -v npm >/dev/null 2>&1; then
  (cd "$REPO_DIR/frontend" && npm install --no-audit --no-fund && npm run build) \
    && echo "Frontend built (served by FastAPI at http://127.0.0.1:8000)."
fi

echo
echo "== Setup complete =="
echo "Local edition run (Wi-Fi off is fine now):"
echo "  cd backend && uvicorn app.main:app --host 127.0.0.1 --port 8000"
echo "  (or with docker: docker compose up --build)"
