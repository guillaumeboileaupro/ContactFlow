import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

logger = logging.getLogger(__name__)


def create_app(database: Path, web_root: Path | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost"],
    )

    @app.get("/health")
    def health() -> JSONResponse:
        try:
            with closing(sqlite3.connect(database, timeout=1)) as connection:
                connection.execute("PRAGMA user_version").fetchone()
        except sqlite3.Error:
            logger.warning("SQLite health check failed")
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    if web_root is not None:
        app.mount("/", StaticFiles(directory=web_root, html=True))

    return app


def production_app() -> FastAPI:
    return create_app(
        Path("/var/lib/contactflow/contactflow.sqlite3"),
        Path("/opt/contactflow/web"),
    )
