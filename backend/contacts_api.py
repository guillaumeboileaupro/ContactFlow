"""Administrative contacts, and the confirmed manual lift of a persistent opt-out."""

import sqlite3
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from backend.http_guard import payload
from backend.imports import migrate
from backend.secure_storage import SecureStorage, StorageUnavailable


class LiftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: StrictInt = Field(gt=0)
    reason: Literal["consent_verified", "import_error"]
    confirm: Literal[True]


def contacts_router(storage: SecureStorage) -> APIRouter:
    router = APIRouter()

    @router.get("/api/contacts")
    def contacts() -> JSONResponse:
        try:
            with storage.open() as connection:
                migrate(connection)
                connection.row_factory = sqlite3.Row
                records = connection.execute("""
                    SELECT c.id, c.eligible, c.opted_out,
                           (SELECT MAX(l.lifted_at) FROM opt_out_lifts l
                            WHERE l.contact_id = c.id) AS opt_out_lifted_at,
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

    @router.post("/api/contacts/opt-out/lift")
    async def lift_opt_out(request: Request) -> JSONResponse:
        """Remove a persistent opt-out after human verification (R06).

        Fail-closed: the contact stays ineligible until a later import states a
        literal "Oui"; a "Non" in any later import opts it out again.
        """
        try:
            body = await payload(request, LiftRequest)
            with storage.open(write=True) as connection:
                migrate(connection)
                with connection:
                    row = connection.execute(
                        "SELECT opted_out FROM contacts WHERE id = ?", (body.id,)
                    ).fetchone()
                    if row is None:
                        raise ValueError("Contact introuvable ; actualisez la liste.")
                    if row[0] != 1:
                        raise ValueError("Ce contact n’est pas désinscrit.")
                    connection.execute(
                        "UPDATE contacts SET opted_out = 0, eligible = 0 WHERE id = ?",
                        (body.id,),
                    )
                    connection.execute(
                        "INSERT INTO opt_out_lifts (contact_id, reason) VALUES (?, ?)",
                        (body.id, body.reason),
                    )
        except StorageUnavailable:
            return JSONResponse({"error": "Stockage indisponible."}, status_code=503)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({"lifted": body.id})

    return router
