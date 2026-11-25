"""Read-only administrative contacts and aggregate statistics."""

import sqlite3
from datetime import datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from backend.imports import migrate
from backend.secure_storage import SecureStorage, StorageUnavailable


def contacts_router(storage: SecureStorage) -> APIRouter:
    router = APIRouter()

    @router.get("/api/contacts")
    def contacts() -> JSONResponse:
        try:
            with storage.open() as connection:
                migrate(connection)
                connection.row_factory = sqlite3.Row
                records = connection.execute("""
                    SELECT c.id, c.eligible,
                           EXISTS(SELECT 1 FROM welcome_history w
                                  WHERE w.contact_id = c.id) AS welcomed,
                           (SELECT w.recorded_at FROM welcome_history w
                            WHERE w.contact_id = c.id) AS welcomed_at,
                           h.statut, h.pseudo, h.nom, h.prenom,
                           h.email, h.telephone, h.adresse, h.registered_at
                    FROM contacts AS c
                    JOIN (SELECT contact_id, MAX(id) AS id FROM contact_history
                          GROUP BY contact_id) AS latest ON latest.contact_id = c.id
                    JOIN contact_history AS h ON h.id = latest.id
                    ORDER BY h.registered_at DESC, c.id
                """).fetchall()
                result = [
                    dict(record)
                    | {
                        "registered_date": datetime.fromisoformat(
                            record["registered_at"]
                        )
                        .date()
                        .isoformat()
                    }
                    for record in records
                ]
        except StorageUnavailable:
            return JSONResponse(
                {"error": "Stockage sécurisé indisponible."},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )
        return JSONResponse({"contacts": result}, headers={"Cache-Control": "no-store"})

    return router
