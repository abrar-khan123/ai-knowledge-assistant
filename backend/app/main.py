"""FastAPI application factory.

Startup sequence (lifespan):
  1. run Alembic migrations to head,
  2. initialize runtime services (LLM provider, embeddings, ChromaDB),
  3. demo mode: idempotent seed of the demo account + sample documents,
  4. start the daily reset background task (demo only).

In demo mode the same app serves the built React frontend - one origin, no CORS.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import __version__
from .config import BACKEND_DIR, settings
from .middleware import RateLimitMiddleware, RequestContextMiddleware
from .routers import auth, chat, conversations, documents, system
from .seed import daily_reset_loop, seed_demo_data
from .services.runtime import runtime

logging.basicConfig(
    level=settings.log_level.upper(),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)s',
)
logger = logging.getLogger("app")


def run_migrations() -> None:
    """Programmatic `alembic upgrade head` (keeps the demo self-healing)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(cfg, "head")
    logger.info("database migrations applied (%s)", settings.db_path)


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_migrations()
    runtime.init(settings)
    if settings.demo_mode:
        ingested = seed_demo_data()
        logger.info("demo seed complete: %s new documents", len(ingested))
        reset_task = asyncio.create_task(daily_reset_loop())
    else:
        reset_task = None
    yield
    if reset_task:
        reset_task.cancel()
    runtime.ready = False


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

# CORS (local dev: Vite on 5173). Demo serves everything from one origin.
if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.add_middleware(RateLimitMiddleware, settings=settings)
app.add_middleware(RequestContextMiddleware)

app.include_router(system.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(conversations.router)


# --- single-origin SPA serving (demo edition + local convenience) ---------------
@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    dist = Path(settings.frontend_dist_dir)
    if not (settings.serve_frontend and dist.exists()):
        return FileResponse(
            Path(BACKEND_DIR / "app" / "static" / "api_only.html"),
            media_type="text/html",
        )
    if full_path and ".." not in full_path:
        candidate = dist / full_path
        if candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(dist / "index.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.bind_host,
        port=settings.port,
        workers=1,  # SQLite: single writer - keep one worker
    )
