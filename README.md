# Enterprise AI Knowledge Assistant

A private, **local-first RAG knowledge assistant**: upload documents, ask questions, get streamed answers with **page-level citations** - fully offline. One codebase, two editions:

| | Local edition | Demo edition (`DEMO_MODE=true`) |
| --- | --- | --- |
| Purpose | Your private knowledge base | Public portfolio demo for recruiters |
| LLM runtime | Ollama (`llama3.2:3b` by default) | llama.cpp in-process (pinned GGUF, ≤ 1B params) |
| Networking | Binds `127.0.0.1` only | One public URL (Hugging Face Space, free CPU) |
| Uploads | PDF / DOCX / TXT up to 25 MB | Disabled |
| Data | Persistent (SQLite WAL + ChromaDB) | Ephemeral: seeds itself on every boot, daily reset |
| Accounts | Unlimited (register) | Single demo account, per-IP rate limits |

**No external AI APIs. No managed cloud databases. No document content ever leaves the runtime host.**

> Live demo URL: `https://<your-space>.hf.space` - see [DEPLOY.md](DEPLOY.md) to make it real in ~20 minutes.
> The Space sleeps after ~48 idle hours and needs 60-120 s to wake; the UI shows a friendly "waking up" state and auto-retries, and a free external pinger keeps it warm.

![Deployment topology: one codebase, two targets](docs/deployment_topology.png)

## How it works

```
Browser (React 18 + Vite + Tailwind)
   │  fetch + ReadableStream (SSE over POST)
   ▼
FastAPI ── JWT auth (15 min access, rotating refresh) ── per-user isolation
   │
   ├─ Ingestion: magic-byte validation → pypdf/python-docx parsing →
   │             tokenizer chunking (650 tokens, 100 overlap, page metadata)
   ├─ ChromaDB (cosine, user_id filter enforced server-side)
   ├─ Embeddings: BAAI/bge-small-en-v1.5 (384-d), cached in ./data/models
   ├─ LLMProvider interface → OllamaProvider | LlamaCppProvider | MockLLMProvider
   └─ SQLite (WAL mode, single writer) via Alembic migrations
```

Every answer returns `filename, page, snippet, score` per source; the UI renders them as citation chips that open the exact snippet. Conversation memory keeps the last 6 turns plus a rolling summary of older ones.

## Quickstart (local edition)

### Option A - Docker Compose (one command)

```bash
cp .env.example backend/.env      # set LLM_BACKEND=ollama and a real JWT_SECRET
docker compose up --build         # ollama + backend + frontend
```

Open http://localhost:5173, register an account, upload a PDF, ask a question.

### Option B - Manual (bare metal)

```bash
bash scripts/setup.sh             # venv, deps, .env, model downloads, frontend build
cd backend
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

After `scripts/setup.sh` finishes you can turn Wi-Fi off: models and indexes live in `backend/data/`. The strict requirement - *"fresh boot with the network disabled: upload, question, streamed answer"* - is what the setup script exists to guarantee.

### The CI/dev mode (no models, no downloads)

`LLM_BACKEND=mock` + `EMBEDDING_BACKEND=deterministic` runs the entire product - streaming, citations, isolation, rate limits - with zero downloads. This is what CI uses.

## Environment variables

Every variable is documented in [`.env.example`](.env.example). Highlights:

| Variable | Default | Notes |
| --- | --- | --- |
| `DEMO_MODE` | `false` | Switches the whole runtime shape (see table above) |
| `LLM_BACKEND` | `mock` | `ollama` \| `llamacpp` \| `mock` |
| `LLM_MODEL` | `llama3.2:3b` | Verify the exact tag at ollama.com/library before pinning |
| `GGUF_REPO` / `GGUF_FILE` | Qwen2.5-0.5B-Instruct Q4_K_M | Demo pin: ≤ 1B params, ≤ 1 GB |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | 384-dim; changing it triggers a full re-index |
| `JWT_SECRET` | change-me | Generate: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `TOP_K` / `MIN_SCORE` | `5` / `0.3` | Retrieval depth / cosine floor |
| `DEMO_CHAT_PER_HOUR` | `10` | Per-IP chat limit in demo (returns HTTP 429) |

## Testing

```bash
cd backend
pip install -r requirements-dev.txt
ruff check app tests
pytest tests/ -v
```

32 tests cover auth + refresh rotation, upload validation (magic bytes, size, allowlist), two-account isolation, SSE chat flow, demo rate limits (429), the daily reset job and `/health`. The golden-set retrieval eval (`tests/test_golden_set.py`) asks **20 questions with known answer pages** and requires ≥ 90% correct citations - current result with the committed sample documents:

```
Golden-set results: top-k 19/20 (95%), top-1 17/20
```

## Project structure

```
├── backend/
│   ├── app/
│   │   ├── main.py            # app factory, lifespan: migrations → seed → reset job
│   │   ├── config.py          # typed settings from .env
│   │   ├── database.py        # SQLite WAL + session factory
│   │   ├── models.py          # users, documents, conversations, messages, refresh_tokens
│   │   ├── security.py        # Argon2id + JWT + refresh rotation
│   │   ├── middleware.py      # request-id, security headers, sliding-window rate limits
│   │   ├── seed.py            # demo seed-on-boot + daily reset job
│   │   ├── routers/           # auth, documents, chat (SSE), conversations, system
│   │   └── services/          # llm/ (3 providers), embeddings, vector_store, ingest, rag, runtime
│   ├── alembic/               # migrations (render_as_batch=True for SQLite)
│   └── tests/                 # 32 tests + golden_set.json
├── frontend/
│   └── src/pages/             # Login, Dashboard, Chat, Documents, History, Status, Settings
├── sample_docs/               # 5 fictional Aurora Systems documents (demo seed + golden set)
├── scripts/                   # setup.sh, make_sample_docs.py, download_models.py
├── Dockerfile                 # demo edition: single container, models baked in
├── backend.Dockerfile         # local edition backend (used by compose)
├── docker-compose.yml         # local edition: ollama + backend + frontend
└── .github/workflows/ci.yml   # ruff + pytest + golden-set gate + frontend build
```

## Security

- Argon2id password hashing (`argon2-cffi`)
- 15-minute JWT access tokens; refresh tokens are opaque, stored hashed, **rotated on use**, invalidated on logout
- Upload allowlist (pdf/docx/txt) + **magic-byte validation**, size cap, filename sanitization
- Per-user document isolation enforced in every DB and vector query (tested with two accounts)
- Rate limits with correct `X-Forwarded-For` handling behind proxies: auth 5/min/IP, chat 10/hour/IP in demo (HTTP 429 + `Retry-After`)
- Deletion removes file + DB rows + vectors with cleanup verification (rolls back if vectors remain)
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) and request-id logging on every call
- No secrets in the repo; `.gitignore` excludes `.env`, `data/`, models

## License notes

- PDF parsing uses **pypdf (MIT)** - deliberately chosen over PyMuPDF, whose AGPL-3.0 terms invite license questions on a public portfolio repo. If you switch to PyMuPDF, note its license visibly here.
- Everything else: FastAPI, SQLAlchemy, ChromaDB, sentence-transformers, Ollama, llama.cpp - all permissively licensed for this use case.

## Acceptance criteria (spec v2)

- [x] Upload a PDF, ask a question, receive a streamed answer with correct page citations
- [x] Golden-set retrieval eval ≥ 90% correct answer pages (19/20 = 95%)
- [x] User A cannot see User B's documents or chats (automated two-account test)
- [x] Local edition works with Wi-Fi off (models pre-downloaded by `scripts/setup.sh`)
- [x] `docker compose up` starts the full local stack with one command
- [ ] Public demo URL works after 48 h idle → deploy via [DEPLOY.md](DEPLOY.md) (needs your HF account)
- [x] Rate limits return HTTP 429 (tested); demo reset job empties demo conversations (tested)
- [x] `/health` returns real state: llm_backend, model, migrations, vector_count, uptime
- [x] CI passes on every push (ruff + pytest + golden-set + frontend build)
