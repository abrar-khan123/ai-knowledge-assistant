# DEPLOY.md - Getting the public demo URL live

Total recurring cost: **$0**. Time: roughly 20 minutes, all steps below.

The demo edition is one Docker image on a Hugging Face Space (Docker SDK, free CPU Basic: 2 vCPU, 16 GB RAM). Free-tier realities and how this project handles them:

| Free-tier behavior | Mitigation in this codebase |
| --- | --- |
| Space sleeps after ~48 h without traffic | Free external pinger GETs `/health` every 10 min (step 4) |
| Cold start 60-120 s after sleep | UI "waking up" state with auto-retry (built in) |
| Ephemeral disk - everything wiped on restart | Idempotent seed-on-boot rebuilds the demo account + sample docs into SQLite + ChromaDB before the first request |
| SQLite write concurrency | Single uvicorn worker (set in the image CMD) |

## Step 1 - Create the GitHub repo and push

```bash
cd rag-knowledge-assistant
git init && git add -A && git commit -m "Enterprise AI Knowledge Assistant v2"
gh repo create <your-github-username>/rag-knowledge-assistant --public --source=. --push
# (or create the repo on github.com and: git remote add origin <url> && git push -u origin main)
```

CI runs immediately: ruff, pytest (32 tests, mock backends - no downloads), golden-set gate, frontend build.

## Step 2 - Create the Hugging Face Space

1. Register at https://huggingface.co (free).
2. **New Space** → name it `rag-knowledge-assistant` (or anything) → **SDK: Docker** → **Hardware: CPU Basic (free)** → **Public** visibility.
3. Add the Space secret `JWT_SECRET` (Settings → Variables and secrets): `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Demo credentials and the demo banner are handled by env defaults; change `DEMO_USER_EMAIL` / `DEMO_USER_PASSWORD` there if you want different ones.

## Step 3 - Push the code to the Space

```bash
git remote add space https://huggingface.co/spaces/<your-hf-username>/rag-knowledge-assistant
git push space main --force
```

The Space builds `Dockerfile` (10-25 min first build: it downloads the pinned Qwen2.5-0.5B GGUF + bge-small embedding model into the image). When it finishes, your URL is live:

```
https://<your-hf-username>-rag-knowledge-assistant.hf.space
```

Paste this into README.md (the placeholder at the top) and your CV/LinkedIn. The Space README should carry this YAML header (HF uses it to route traffic):

```yaml
---
title: Enterprise AI Knowledge Assistant
emoji: "\U0001F4C4"
sdk: docker
app_port: 7860
---
```

(If the Space shows "App port" errors, this header is why. Add `README.md` at the Space repo root with it.)

**Verify**: open the URL, sign in with the demo credentials shown on the login card, ask "What is the nightly hotel limit in Europe?" - the streamed answer should cite `aurora_travel_expense_policy.pdf, p.2`.

## Step 4 - Keep it warm (free)

Register one monitor against `https://<your-space>.hf.space/health`:

- **UptimeRobot**: free account → Add New Monitor → HTTP(s) → the URL above → 10-minute interval.
- or **cron-job.org**: every 10 minutes, GET `/health`.

While the pinger runs, recruiters never hit a cold start.

## Step 5 - Watch it (optional)

- `GET /health` returns `{status, llm_backend, model, db_migrations_current, storage_free, vector_count, uptime}` - wire it to any monitor.
- Structured request logs (request id, method, path, status, duration) appear in the Space logs.

## Upgrade paths (only if the free tier ever limits you)

| Option | Cost | What changes |
| --- | --- | --- |
| HF paid CPU | ~$9/mo | No sleep, same image, same Space settings |
| Any 2 vCPU / 4 GB VPS | ~$5/mo | Run the identical image: `docker run -p 443:7860 -e JWT_SECRET=... rag-demo` behind Caddy/nginx |
| Oracle Cloud Always Free ARM | $0 (signup capacity permitting) | Same image on always-on hardware |

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| Build fails downloading the GGUF | Wrong `GGUF_REPO`/`GGUF_FILE`. Verify the file exists in the repo, e.g. `qwen2.5-0.5b-instruct-q4_k_m.gguf` under Qwen/Qwen2.5-0.5B-Instruct-GGUF |
| Space starts but `/health` says `llm_ok: false` | GGUF path mismatch: `GGUF_PATH` must equal `/app/data/models/gguf/<GGUF_FILE>` (the Dockerfile sets this from `GGUF_FILE`) |
| Answers say "could not find" | Seeding didn't finish - check Space logs for `demo seed complete: N new documents`; restart the Space (seed is idempotent) |
| 503 on chat | The LLM backend wasn't ready yet; the UI shows a friendly toast and `/health` reports the backend status |
| Sleeps anyway despite the pinger | Pinger interval must be < 10 min and monitor must be enabled; check its last-log timestamps |
| `database is locked` | More than one uvicorn worker somehow started - the CMD pins `--workers 1`; SQLite requires it |
