"""Same-origin endpoints for reviewing and applying a workbook."""

import hashlib
import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from backend.csv_import import CSV_CONTENT_TYPE, parse_csv_report
from backend.imports import (
    MAX_FILE,
    ImportErrorDetail,
    migrate,
    parse_workbook_report,
    record_import_file,
    save_import,
)
from backend.secure_storage import SecureStorage, StorageUnavailable

CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def import_router(storage: SecureStorage) -> APIRouter:
    router = APIRouter()
    previews: dict[str, str] = {}

    async def read_request(request: Request) -> tuple[bytes, str]:
        origin = request.headers.get("origin", "")
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.netloc != request.headers.get("host")
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ImportErrorDetail("Origine non autorisée.")
        kind = request.headers.get("content-type")
        if kind not in {CONTENT_TYPE, CSV_CONTENT_TYPE}:
            raise ImportErrorDetail("Type de fichier incorrect.")
        chunks = bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks) > MAX_FILE:
                raise ImportErrorDetail("Fichier trop volumineux.")
        return bytes(chunks), kind

    def parse(data: bytes, kind: str):
        if kind == CSV_CONTENT_TYPE:
            return parse_csv_report(data)
        return parse_workbook_report(data)

    @router.post("/api/import/preview")
    async def preview(request: Request) -> JSONResponse:
        try:
            data, kind = await read_request(request)
            rows, errors, warnings = parse(data, kind)
            with storage.open() as connection:
                migrate(connection)
        except StorageUnavailable:
            return JSONResponse(
                {"error": "Stockage sécurisé indisponible."}, status_code=503
            )
        except ImportErrorDetail as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        token = None
        if not errors and rows:
            token = secrets.token_urlsafe(32)
            previews.clear()
            previews[token] = hashlib.sha256(kind.encode() + b"\0" + data).hexdigest()
        return JSONResponse(
            {"rows": rows, "errors": errors, "warnings": warnings, "token": token}
        )

    @router.post("/api/import/confirm")
    async def confirm(request: Request) -> JSONResponse:
        try:
            data, kind = await read_request(request)
            token = request.headers.get("x-contactflow-preview", "")
            digest = previews.pop(token, None)
            if not digest or not secrets.compare_digest(
                digest, hashlib.sha256(kind.encode() + b"\0" + data).hexdigest()
            ):
                raise ImportErrorDetail("Prévisualisation invalide ou expirée.")
            rows, errors, _ = parse(data, kind)
            if errors or not rows:
                raise ImportErrorDetail("Le fichier contient des erreurs.")
            with storage.open(write=True) as connection:
                migrate(connection)
                save_import(connection, rows)
                record_import_file(
                    connection,
                    hashlib.sha256(data).hexdigest(),
                    "csv" if kind == CSV_CONTENT_TYPE else "xlsx",
                    "upload",
                    len(rows),
                )
        except ImportErrorDetail as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except StorageUnavailable:
            return JSONResponse({"error": "Import indisponible."}, status_code=503)
        return JSONResponse({"imported": len(rows)})

    return router
