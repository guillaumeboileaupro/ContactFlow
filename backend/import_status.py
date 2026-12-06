"""Aggregate import status for the dashboard (T13): counts and dates only.

Never returns a file name, a digest or a contact value, so the same payload
can later back a local, read-only status tool (T10) without disclosing data.
"""

from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from backend.imports import migrate
from backend.inbox import Inbox
from backend.secure_storage import SecureStorage, StorageUnavailable

STATUSES = ("valid", "invalid", "unreadable", "too_large")


def _sqlite_utc(value: str | None) -> str | None:
    """SQLite CURRENT_TIMESTAMP (UTC, no offset) to ISO 8601 with offset."""
    if value is None:
        return None
    return datetime.fromisoformat(value).replace(tzinfo=UTC).isoformat()


def _last(connection, source: str | None) -> dict | None:
    query = "SELECT imported_at, kind, source, row_count FROM import_files"
    params: tuple = ()
    if source is not None:
        query += " WHERE source = ?"
        params = (source,)
    row = connection.execute(
        query + " ORDER BY imported_at DESC, rowid DESC LIMIT 1", params
    ).fetchone()
    if row is None:
        return None
    return {
        "at": _sqlite_utc(row[0]),
        "kind": row[1],
        "source": row[2],
        "rows": row[3],
    }


def import_status(storage: SecureStorage, inbox: Inbox | None) -> dict:
    status: dict = {"storage": "ok"}
    try:
        with storage.open() as connection:
            migrate(connection)
            totals = dict(
                connection.execute(
                    "SELECT source, count(*) FROM import_files GROUP BY source"
                ).fetchall()
            )
            if inbox is not None:
                inbox.mark_imported(connection)  # not only at the next scan (#22)
            status |= {
                "imports": {
                    "total": sum(totals.values()),
                    "upload": totals.get("upload", 0),
                    "inbox": totals.get("inbox", 0),
                },
                "last_import": _last(connection, None),
                "last_inbox_import": _last(connection, "inbox"),
            }
    except (StorageUnavailable, ValueError):
        status |= {
            "storage": "unavailable",
            "imports": None,
            "last_import": None,
            "last_inbox_import": None,
        }
    if inbox is None:
        status["inbox"] = None
        return status
    files = list(inbox.files.values())
    status["inbox"] = {
        "scanned_at": None
        if inbox.scanned_at is None
        else datetime.fromtimestamp(inbox.scanned_at, UTC).isoformat(),
        "folder_error": bool(inbox.last_error),
        "files": len(files),
        "by_status": {s: sum(1 for f in files if f.status == s) for s in STATUSES},
        "row_errors": sum(f.errors for f in files if f.status == "invalid"),
        "awaiting_confirmation": sum(
            1 for f in files if f.status == "valid" and not f.imported_at
        ),
        "already_imported": sum(1 for f in files if f.imported_at),
    }
    return status


def import_status_router(storage: SecureStorage, inbox: Inbox | None) -> APIRouter:
    router = APIRouter()

    @router.get("/api/import/status")
    def status() -> JSONResponse:
        return JSONResponse(
            import_status(storage, inbox), headers={"Cache-Control": "no-store"}
        )

    return router
