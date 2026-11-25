"""Prepare neutral messages for manual sending and record confirmed sends."""

import re
import secrets
import time
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from backend.imports import migrate
from backend.secure_storage import SecureStorage, StorageUnavailable

EMAIL_SAFE = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z]{2,63}")
SUBJECT = "Bienvenue"
BASE_BODY = "Bonjour,\n\nBienvenue et merci pour votre inscription.\n\nCordialement"
PHONE_BODY = (
    "\n\nSi vous le souhaitez, vous pouvez nous communiquer votre numéro de téléphone."
)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[StrictInt] = Field(min_length=1, max_length=500)
    limit: StrictInt = Field(ge=1, le=500)
    include_phone: bool = False


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=100)
    sent: Literal[True]


async def payload[Model: BaseModel](request: Request, schema: type[Model]) -> Model:
    origin = urlsplit(request.headers.get("origin", ""))
    if (
        origin.scheme not in {"http", "https"}
        or origin.netloc != request.headers.get("host")
        or origin.path
        or origin.query
        or origin.fragment
    ):
        raise ValueError("Origine non autorisée.")
    if request.headers.get("content-type") != "application/json":
        raise ValueError("Type de requête incorrect.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 16384:
            raise ValueError("Requête trop volumineuse.")
    try:
        return schema.model_validate_json(data)
    except ValidationError:
        raise ValueError("Requête invalide.") from None


def mail_router(storage: SecureStorage) -> APIRouter:
    router = APIRouter()
    issued: dict[str, tuple[float, tuple[tuple[int, int], ...]]] = {}

    @router.post("/api/manual-mail/prepare")
    async def prepare(request: Request) -> JSONResponse:
        try:
            selection = await payload(request, Selection)
            ids = selection.ids
            if (
                any(i <= 0 for i in ids)
                or len(set(ids)) != len(ids)
                or len(ids) > selection.limit
            ):
                raise ValueError("Sélection ou limite invalide.")
            with storage.open() as connection:
                migrate(connection)
                results = []
                for contact_id in ids:
                    record = connection.execute(
                        """SELECT c.email_key, c.eligible, h.telephone, h.id,
                           EXISTS(SELECT 1 FROM welcome_history AS w
                                  WHERE w.contact_id = c.id)
                           FROM contacts AS c JOIN contact_history AS h
                           ON h.id = (SELECT MAX(id) FROM contact_history
                                      WHERE contact_id = c.id)
                           WHERE c.id = ?""",
                        (contact_id,),
                    ).fetchone()
                    if (
                        not record
                        or record[1] != 1
                        or record[4]
                        or not EMAIL_SAFE.fullmatch(record[0])
                    ):
                        raise ValueError(
                            "Sélection périmée, non autorisée ou déjà accueillie."
                        )
                    if selection.include_phone and record[2].strip():
                        raise ValueError(
                            "La clause téléphone exige des contacts sans téléphone."
                        )
                    results.append((contact_id, record))
                fingerprint = tuple(
                    (contact_id, record[3]) for contact_id, record in results
                )
                token = secrets.token_urlsafe(32)
                now = time.monotonic()
                issued.clear()
                issued[token] = (now + 1800, fingerprint)
                body = BASE_BODY.replace(
                    "\n\nCordialement",
                    (PHONE_BODY if selection.include_phone else "")
                    + "\n\nCordialement",
                )
                return JSONResponse(
                    {
                        "bcc": "; ".join(record[0] for _, record in results),
                        "subject": SUBJECT,
                        "body": body,
                        "token": token,
                    },
                    headers={"Cache-Control": "no-store"},
                )
        except (ValueError, StorageUnavailable) as exc:
            status = 503 if isinstance(exc, StorageUnavailable) else 400
            return JSONResponse(
                {"error": "Stockage indisponible." if status == 503 else str(exc)},
                status_code=status,
            )

    @router.post("/api/manual-mail/record")
    async def record(request: Request) -> JSONResponse:
        try:
            confirmation = await payload(request, Confirmation)
            pending = issued.pop(confirmation.token, None)
            if not pending or pending[0] < time.monotonic():
                raise ValueError("Préparation périmée ; préparez à nouveau le message.")
            with storage.open(write=True) as connection:
                migrate(connection)
                with connection:
                    for contact_id, history_id in pending[1]:
                        current = connection.execute(
                            """SELECT c.eligible,
                            (SELECT MAX(id) FROM contact_history
                             WHERE contact_id = c.id),
                            EXISTS(SELECT 1 FROM welcome_history
                             WHERE contact_id = c.id)
                            FROM contacts c WHERE c.id = ?""",
                            (contact_id,),
                        ).fetchone()
                        if not current or current != (1, history_id, 0):
                            raise ValueError(
                                "Sélection modifiée ou envoi déjà enregistré."
                            )
                        connection.execute(
                            "INSERT INTO welcome_history (contact_id) VALUES (?)",
                            (contact_id,),
                        )
            return JSONResponse({"recorded": len(pending[1])})
        except (ValueError, StorageUnavailable) as exc:
            status = 503 if isinstance(exc, StorageUnavailable) else 400
            return JSONResponse(
                {"error": "Stockage indisponible." if status == 503 else str(exc)},
                status_code=status,
            )

    return router
