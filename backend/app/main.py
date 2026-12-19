"""FastAPI application: HTTP concerns only. Business rules live in services and domain."""

from __future__ import annotations

import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import errors
from app.api.v1.router import api_router
from app.core.logging import configure_logging
from app.core.settings import get_settings

logger = logging.getLogger("sentinelmesh.api")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()  # fails fast on invalid configuration
    configure_logging(settings.log_level)
    if settings.seed_demo_users:
        from app.db.seed import seed_users
        from app.db.session import session_scope

        with session_scope() as db:
            seed_users(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="SentinelMesh AI API", version="1.0.0", lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                       allow_credentials=True, allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "X-Requested-With", "Idempotency-Key"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if REQUEST_ID_RE.match(incoming) else f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = rid
        started = time.monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        logger.info("request", extra={"request_id": rid, "method": request.method,
                                      "path": request.url.path, "status": response.status_code,
                                      "duration_ms": int((time.monotonic() - started) * 1000)})
        return response

    errors.install(app)
    app.include_router(api_router)

    @app.get("/health/live", include_in_schema=False)
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", include_in_schema=False)
    def ready():
        from app.db.session import get_engine

        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception:  # noqa: BLE001
            db_ok = False
        model = "disabled"
        if settings.model_enabled:
            from app.adapters.model_client import OllamaClient

            client = OllamaClient(settings.ollama_base_url, settings.ollama_model, 3)
            model = "available" if client.available() else "unavailable"
        # Model outages never make the API unready: cases stay browsable.
        body = {"status": "ok" if db_ok else "unavailable", "model": model}
        from fastapi.responses import JSONResponse

        return JSONResponse(body, status_code=200 if db_ok else 503)

    return app


app = create_app()
