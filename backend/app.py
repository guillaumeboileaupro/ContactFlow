import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from backend.contacts_api import contacts_router
from backend.import_api import import_router
from backend.imports import migrate
from backend.maintenance_api import maintenance_router
from backend.manual_mail import mail_router
from backend.secure_storage import SecureStorage, StorageUnavailable

logger = logging.getLogger(__name__)

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=()",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}


def create_app(
    database: Path, web_root: Path | None = None, key_file: Path | None = None
) -> FastAPI:
    storage = SecureStorage(database, key_file or database.with_suffix(".key"))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost"],
    )

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.get("/health")
    def health() -> JSONResponse:
        try:
            with storage.open(write=not database.exists()) as connection:
                migrate(connection)
        except StorageUnavailable:
            logger.warning("SQLite health check failed")
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    app.include_router(import_router(storage))
    app.include_router(contacts_router(storage))
    app.include_router(mail_router(storage))
    app.include_router(maintenance_router(storage))

    if web_root is not None:
        app.mount("/", StaticFiles(directory=web_root, html=True))

    return app


def production_app() -> FastAPI:
    return create_app(
        Path("/var/lib/contactflow/contactflow.encrypted"),
        Path("/opt/contactflow/web"),
        Path("/var/lib/contactflow-keys/storage.key"),
    )
