"""FastAPI application entry point."""

from __future__ import annotations

import json
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from voxcode.api import services
from voxcode.api.routes.agent import router as agent_router
from voxcode.api.routes.config import router as config_router
from voxcode.api.routes.crew import pages as crew_pages
from voxcode.api.routes.crew import router as crew_router
from voxcode.api.routes.explore import pages as explore_pages
from voxcode.api.routes.explore import router as explore_router
from voxcode.api.routes.flow import pages as flow_pages
from voxcode.api.routes.flow import router as flow_router
from voxcode.api.routes.health import router as health_router
from voxcode.api.routes.index import router as index_router
from voxcode.api.routes.review import pages as review_pages
from voxcode.api.routes.review import router as review_router
from voxcode.api.routes.voice import router as voice_router
from voxcode.api.security import LocalSecurityMiddleware
from voxcode.config.paths import ensure_storage_dirs
from voxcode.config.settings import settings
from voxcode.monitoring import tracing

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("voxcode")

UI_DIR = Path(__file__).parent / "ui"


def _warm_up() -> None:
    """Load heavy models in the background so the first request is fast."""
    services.registry.get_embedder()
    services.registry.get_reranker()
    services.registry.get_stt()
    services.memory()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_storage_dirs()
    if settings.API_TOKEN and not settings.API_TOKEN.isascii():
        logger.warning(
            "API_TOKEN contains non-ASCII characters; HTTP clients disagree on how to send them. Use ASCII."
        )
    if not settings.API_TOKEN and settings.HOST not in ("127.0.0.1", "localhost", "::1"):
        logger.warning(
            "Listening on %s with no API_TOKEN: anyone who can reach this port can index, read and patch "
            "the repositories this server can see. Set API_TOKEN, or bind to 127.0.0.1.",
            settings.HOST,
        )
    if settings.INTENT_MODEL:  # cheap; trains once per install, then loads from cache
        from voxcode.agent.planner.intent_model import default_model

        threading.Thread(target=default_model, name="intent-warmup", daemon=True).start()
    if settings.PRELOAD_MODELS:
        threading.Thread(target=_warm_up, name="model-warmup", daemon=True).start()
    yield
    services.watcher.stop_all()
    services.registry.unload()


app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan)

if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-VoxCode-Token"],
    )
app.add_middleware(LocalSecurityMiddleware)
tracing.setup(app)

app.include_router(health_router)
app.include_router(agent_router)
app.include_router(voice_router)
app.include_router(index_router)
app.include_router(config_router)
app.include_router(review_router)
app.include_router(crew_router)
app.include_router(crew_pages)
app.include_router(flow_router)
app.include_router(flow_pages)
app.include_router(explore_router)
app.include_router(explore_pages)
app.include_router(review_pages)

try:
    from prometheus_client import make_asgi_app

    app.mount("/metrics", make_asgi_app())
except ImportError:  # pragma: no cover
    logger.info("prometheus-client not installed; /metrics disabled")

if UI_DIR.exists():
    app.mount("/static", StaticFiles(directory=UI_DIR), name="static")


_FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#ff2e43"/>'
    '<path d="M16 7a4 4 0 0 0-4 4v5a4 4 0 0 0 8 0v-5a4 4 0 0 0-4-4zM9 15a7 7 0 0 0 14 0M16 22v4" stroke="#ffffff" '
    'stroke-width="2.4" fill="none" stroke-linecap="round"/></svg>'
)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(_FAVICON, media_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})


@app.get("/", include_in_schema=False)
def root():
    index_file = UI_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse({"name": settings.APP_NAME, "version": settings.APP_VERSION, "docs_url": "/docs"})
    html = index_file.read_text(encoding="utf-8")
    # Same-origin page: other sites cannot read it, so it can carry the token.
    token_json = json.dumps(settings.API_TOKEN).replace("<", "\\u003c")
    token_script = f"<script>window.VOXCODE_TOKEN = {token_json};</script>"
    return HTMLResponse(html.replace("</head>", f"{token_script}\n</head>", 1))


def main() -> None:
    import uvicorn

    uvicorn.run("voxcode.main:app", host=settings.HOST, port=settings.PORT, reload=settings.RELOAD)


if __name__ == "__main__":
    main()
