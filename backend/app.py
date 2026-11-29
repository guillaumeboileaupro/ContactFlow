import asyncio
import contextlib
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

from backend.contacts_api import contacts_router
from backend.import_api import import_router
from backend.import_status import import_status_router
from backend.imports import migrate
from backend.inbox import Inbox, inbox_router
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
    database: Path,
    web_root: Path | None = None,
    key_file: Path | None = None,
    inbox_dir: Path | None = None,
    inbox_interval: float = 300,
) -> FastAPI:
    storage = SecureStorage(database, key_file or database.with_suffix(".key"))
    inbox = Inbox(inbox_dir, storage) if inbox_dir is not None else None

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        task = None
        if inbox is not None and inbox_interval > 0:
            task = asyncio.create_task(inbox.run(inbox_interval))
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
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
        except (StorageUnavailable, ValueError):
            logger.warning("SQLite health check failed")
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    app.include_router(import_router(storage))
    app.include_router(import_status_router(storage, inbox))
    app.include_router(contacts_router(storage))
    app.include_router(mail_router(storage))
    app.include_router(maintenance_router(storage))
    if inbox is not None:
        app.include_router(inbox_router(inbox))

    if web_root is not None:
        app.mount("/", StaticFiles(directory=web_root, html=True))

    return app


def configure_logging() -> None:
    """Emit the application's aggregate INFO logs (counts only, no contact data)."""
    app_logger = logging.getLogger("backend")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)
    app_logger.propagate = False


def production_app() -> FastAPI:
    configure_logging()
    return create_app(
        Path("/var/lib/contactflow/contactflow.encrypted"),
        Path("/opt/contactflow/web"),
        Path("/var/lib/contactflow-keys/storage.key"),
        inbox_dir=Path(
            os.environ.get("CONTACTFLOW_INBOX", "/var/lib/contactflow-inbox")
        ),
        inbox_interval=float(os.environ.get("CONTACTFLOW_INBOX_INTERVAL", "300")),
    )
