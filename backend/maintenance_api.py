"""Same-origin endpoints for encrypted backup, restore and contact deletion."""

import asyncio
import base64
import binascii
import sqlite3
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from backend.backup import (
    MAX_BACKUP,
    decrypt_backup,
    encrypt_backup,
    load_backup,
    merge_current,
)
from backend.http_guard import payload
from backend.imports import migrate
from backend.retention import delete_contacts
from backend.secure_storage import SecureStorage, StorageUnavailable

PASSPHRASE = Field(min_length=12, max_length=256)
ENCODED_BACKUP = (MAX_BACKUP // 3 + 1) * 4
RESTORE_LIMIT = ENCODED_BACKUP + 4096


class BackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passphrase: str = PASSPHRASE


class RestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    passphrase: str = PASSPHRASE
    backup: str = Field(min_length=1, max_length=ENCODED_BACKUP)
    confirm: Literal[True]


class DeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[StrictInt] = Field(min_length=1, max_length=10000)
    confirm: Literal[True]


def error(exc: Exception) -> JSONResponse:
    if isinstance(exc, StorageUnavailable):
        return JSONResponse({"error": "Stockage indisponible."}, status_code=503)
    return JSONResponse({"error": str(exc)}, status_code=400)


def maintenance_router(storage: SecureStorage) -> APIRouter:
    router = APIRouter()

    @router.post("/api/backup")
    async def backup(request: Request) -> Response:
        try:
            body = await payload(request, BackupRequest)
            with storage.open(write=True) as connection:
                migrate(connection)
                connection.execute("VACUUM")
                plain = connection.serialize()
        except (ValueError, StorageUnavailable) as exc:
            return error(exc)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        # scrypt (about 128 MiB, CPU-bound) runs in a worker thread so the event
        # loop keeps serving other requests (#8 review).
        sealed = await asyncio.to_thread(encrypt_backup, plain, body.passphrase)
        return Response(
            sealed,
            media_type="application/octet-stream",
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": (
                    f'attachment; filename="contactflow-{stamp}.cfbackup"'
                ),
            },
        )

    @router.post("/api/restore")
    async def restore(request: Request) -> JSONResponse:
        restored: sqlite3.Connection | None = None
        try:
            body = await payload(request, RestoreRequest, limit=RESTORE_LIMIT)
            try:
                blob = base64.b64decode(body.backup, validate=True)
            except binascii.Error:
                raise ValueError("Fichier de sauvegarde invalide.") from None
            # Only scrypt leaves the event loop: the SQLite connection built by
            # load_backup must stay in the thread that uses it.
            plain = await asyncio.to_thread(decrypt_backup, blob, body.passphrase)
            restored = load_backup(plain)
            with storage.open(write=True) as connection:
                migrate(connection)
                merge_current(connection, restored)
                connection.deserialize(restored.serialize())
                count = connection.execute("SELECT count(*) FROM contacts").fetchone()
        except (ValueError, StorageUnavailable) as exc:
            return error(exc)
        finally:
            if restored is not None:
                restored.close()
        return JSONResponse({"restored": count[0]})

    @router.post("/api/contacts/delete")
    async def delete(request: Request) -> JSONResponse:
        try:
            body = await payload(request, DeleteRequest, limit=256 * 1024)
            if any(i <= 0 for i in body.ids) or len(set(body.ids)) != len(body.ids):
                raise ValueError("Sélection invalide.")
            with storage.open(write=True) as connection:
                migrate(connection)
                deleted = delete_contacts(connection, body.ids)
        except (ValueError, StorageUnavailable) as exc:
            return error(exc)
        return JSONResponse({"deleted": deleted})

    return router
