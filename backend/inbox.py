"""Scheduled validation of files dropped in a local, read-only inbox folder (T09).

Working hypothesis (pending T08): the user drops XLSX or CSV exports by hand in
the inbox. A periodic scan only validates them; nothing is imported until the
user previews a file and confirms it in the interface. Files are recognised by
their SHA-256, so an identical file is reported as already imported, and the
row-level idempotency of save_import makes a repeated import change nothing.
Logs carry aggregate counts only: never file names or contact values.
"""

import asyncio
import errno
import hashlib
import logging
import os
import secrets
import stat as stat_mode
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.csv_import import parse_csv_report
from backend.http_guard import payload
from backend.imports import (
    MAX_FILE,
    imported_at,
    migrate,
    parse_workbook_report,
    record_import_file,
    save_import,
)
from backend.secure_storage import SecureStorage, StorageUnavailable

logger = logging.getLogger(__name__)

KINDS = {".xlsx": "xlsx", ".csv": "csv"}
MAX_FILES = 50
TOKEN_LIFETIME = 900
MAX_TOKENS = 20


@dataclass
class InboxFile:
    name: str
    kind: str
    size: int
    status: str  # valid | invalid | unreadable | too_large
    digest: str = ""
    rows: int = 0
    errors: int = 0
    warnings: int = 0
    imported_at: str | None = None


class EmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)


class ConfirmRequest(FileRequest):
    token: str = Field(min_length=20, max_length=100)
    confirm: Literal[True]


def parse(kind: str, data: bytes):
    return parse_csv_report(data) if kind == "csv" else parse_workbook_report(data)


class Inbox:
    def __init__(self, folder: Path, storage: SecureStorage):
        self.folder = folder
        self.storage = storage
        self.files: dict[str, InboxFile] = {}
        self.scanned_at: float | None = None
        self.last_error = ""
        # name -> (size, mtime, inode, ctime, result): a same-size copy with a
        # preserved mtime (cp -p) still changes the inode or the ctime.
        self._cache: dict[str, tuple[int, int, int, int, InboxFile]] = {}
        self._lock = threading.Lock()

    def _entries(self) -> list[os.DirEntry]:
        entries = [
            entry
            for entry in os.scandir(self.folder)
            if not entry.name.startswith(".")
            and Path(entry.name).suffix.lower() in KINDS
            and entry.is_file(follow_symlinks=False)
        ]
        return sorted(entries, key=lambda e: e.name)[:MAX_FILES]

    def _read_bytes(self, name: str) -> bytes:
        """Read a regular file only. O_NONBLOCK keeps a FIFO or device swapped in
        after the scan from blocking the open; fstat then refuses it."""
        fd = os.open(
            self.folder / name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
        )
        try:
            if not stat_mode.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL)  # reported as "Fichier illisible."
        except BaseException:
            os.close(fd)
            raise
        with os.fdopen(fd, "rb") as source:
            return source.read(MAX_FILE + 1)

    def read(self, name: str) -> tuple[str, bytes]:
        """Read one inbox file by its listed name; refuse anything else."""
        if name not in self.files or Path(name).name != name:
            raise ValueError("Fichier de la boîte de dépôt introuvable ; actualisez.")
        data = self._read_bytes(name)
        if len(data) > MAX_FILE:
            raise ValueError("Fichier trop volumineux.")
        return KINDS[Path(name).suffix.lower()], data

    def scan(self) -> dict[str, int]:
        """Validate every inbox file; unreadable ones are retried next scan."""
        with self._lock:  # scheduled and on-demand scans run in worker threads
            return self._scan()

    def _scan(self) -> dict[str, int]:
        found: dict[str, InboxFile] = {}
        try:
            entries = self._entries()
        except OSError:
            self.last_error = "Boîte de dépôt inaccessible."
            logger.warning("Inbox scan failed: folder not readable")
            return {}
        self.last_error = ""
        for entry in entries:
            kind = KINDS[Path(entry.name).suffix.lower()]
            try:
                stat = entry.stat(follow_symlinks=False)
            except OSError:
                found[entry.name] = InboxFile(entry.name, kind, 0, "unreadable")
                continue
            signature = (stat.st_size, stat.st_mtime_ns, stat.st_ino, stat.st_ctime_ns)
            cached = self._cache.get(entry.name)
            if cached and cached[:4] == signature:
                found[entry.name] = cached[4]
                continue
            if stat.st_size > MAX_FILE:
                found[entry.name] = InboxFile(
                    entry.name, kind, stat.st_size, "too_large"
                )
                continue
            try:
                data = self._read_bytes(entry.name)
            except OSError:
                found[entry.name] = InboxFile(
                    entry.name, kind, stat.st_size, "unreadable"
                )
                continue
            item = InboxFile(
                entry.name, kind, len(data), "valid", hashlib.sha256(data).hexdigest()
            )
            try:
                rows, errors, warnings = parse(kind, data)
                item.rows, item.errors, item.warnings = len(rows), len(errors), len(
                    warnings
                )
                if errors or not rows:
                    item.status = "invalid"
            except Exception:  # one bad file must not stop the scan or leak in logs
                item.status, item.errors = "invalid", 1
            found[entry.name] = item
            self._cache[entry.name] = (*signature, item)
        self._cache = {k: v for k, v in self._cache.items() if k in found}
        self._mark_imported(found)
        self.files = found
        self.scanned_at = time.time()
        counts = {
            status: sum(1 for f in found.values() if f.status == status)
            for status in ("valid", "invalid", "unreadable", "too_large")
        }
        counts["already_imported"] = sum(1 for f in found.values() if f.imported_at)
        logger.info(
            "Inbox scan: %d file(s), %d valid, %d invalid, %d unreadable, "
            "%d too large, %d already imported",
            len(found), counts["valid"], counts["invalid"], counts["unreadable"],
            counts["too_large"], counts["already_imported"],
        )
        return counts

    def _mark_imported(self, files: dict[str, InboxFile]) -> None:
        try:
            with self.storage.open() as connection:
                migrate(connection)
                self.mark_imported(connection, files)
        except (StorageUnavailable, ValueError):
            logger.warning("Inbox scan: storage unavailable, import status unknown")

    def mark_imported(
        self, connection, files: dict[str, InboxFile] | None = None
    ) -> None:
        """Refresh "already imported" from the database, by digest only.

        Imports by upload, restores and deletions change it without touching
        the folder, so readers refresh it instead of waiting for a scan (#22).
        """
        for item in (self.files if files is None else files).values():
            if item.digest:
                item.imported_at = imported_at(connection, item.digest)

    def refresh_imported(self) -> None:
        self._mark_imported(self.files)

    async def run(self, interval: float) -> None:
        while True:
            try:
                await asyncio.to_thread(self.scan)
            except Exception as exc:  # keep the schedule alive; no path or value
                logger.warning("Inbox scan failed: %s", type(exc).__name__)
            await asyncio.sleep(interval)


def inbox_router(inbox: Inbox) -> APIRouter:
    router = APIRouter()
    tokens: dict[str, tuple[float, str, str]] = {}  # token -> (expiry, name, digest)

    def read_and_parse(name: str):
        kind, data = inbox.read(name)
        return kind, data, parse(kind, data)

    def listing() -> JSONResponse:
        return JSONResponse(
            {
                "files": [asdict(item) for item in inbox.files.values()],
                "scanned_at": inbox.scanned_at,
                "error": inbox.last_error,
            },
            headers={"Cache-Control": "no-store"},
        )

    @router.get("/api/inbox")
    def files() -> JSONResponse:
        inbox.refresh_imported()
        return listing()

    @router.post("/api/inbox/scan")
    async def scan(request: Request) -> JSONResponse:
        try:
            await payload(request, EmptyRequest)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        await asyncio.to_thread(inbox.scan)
        return listing()

    @router.post("/api/inbox/preview")
    async def preview(request: Request) -> JSONResponse:
        try:
            body = await payload(request, FileRequest)
            # Worker thread: reading and parsing never block the event loop.
            kind, data, (rows, errors, warnings) = await asyncio.to_thread(
                read_and_parse, body.name
            )
        except OSError:
            return JSONResponse({"error": "Fichier illisible."}, status_code=400)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        token = None
        if rows and not errors:
            now = time.monotonic()
            for stale in [t for t, v in tokens.items() if v[0] < now]:
                del tokens[stale]
            while len(tokens) >= MAX_TOKENS:
                del tokens[next(iter(tokens))]
            token = secrets.token_urlsafe(32)
            digest = hashlib.sha256(data).hexdigest()
            tokens[token] = (now + TOKEN_LIFETIME, body.name, digest)
        return JSONResponse(
            {"rows": rows, "errors": errors, "warnings": warnings, "token": token},
            headers={"Cache-Control": "no-store"},
        )

    @router.post("/api/inbox/confirm")
    async def confirm(request: Request) -> JSONResponse:
        reserved = None
        try:
            body = await payload(request, ConfirmRequest)
            pending = tokens.get(body.token)
            if not pending or pending[0] < time.monotonic() or pending[1] != body.name:
                raise ValueError("Prévisualisation invalide ou expirée.")
            # Reserved before the read is awaited: a concurrent confirmation with the
            # same token is refused (#37 review). Given back if the import fails.
            reserved = (body.token, tokens.pop(body.token))
            kind, data, (rows, errors, _) = await asyncio.to_thread(
                read_and_parse, body.name
            )
            digest = hashlib.sha256(data).hexdigest()
            if not secrets.compare_digest(digest, pending[2]):
                raise ValueError("Le fichier a changé depuis la prévisualisation.")
            if errors or not rows:
                raise ValueError("Le fichier contient des erreurs.")
            with inbox.storage.open(write=True) as connection:
                migrate(connection)
                counts = save_import(connection, rows)
                record_import_file(connection, digest, kind, "inbox", len(rows))
            reserved = None
        except StorageUnavailable:
            return JSONResponse({"error": "Import indisponible."}, status_code=503)
        except OSError:
            return JSONResponse({"error": "Fichier illisible."}, status_code=400)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        finally:
            if reserved is not None:
                tokens[reserved[0]] = reserved[1]
        logger.info(
            "Inbox import: %d row(s), %d new, %d changed, %d unchanged",
            len(rows), counts["new"], counts["changed"], counts["unchanged"],
        )
        await asyncio.to_thread(inbox.scan)
        return JSONResponse({"imported": len(rows)} | counts)

    return router
