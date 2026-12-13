"""Prepare neutral messages for manual sending and record confirmed sends."""

import re
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from backend.http_guard import payload
from backend.imports import migrate
from backend.secure_storage import SecureStorage, StorageUnavailable

EMAIL_SAFE = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z]{2,63}")
SUBJECT = "Bienvenue"
BASE_BODY = "Bonjour,\n\nBienvenue et merci pour votre inscription.\n\nCordialement"
TOKEN_LIFETIME = 1800
# Proton Mail Free: 50 sends per hour, each Bcc recipient counting (T11).
MAX_RECIPIENTS = 50
MAX_PENDING = 20
EXPIRED = (
    "Préparation expirée. Si ce message a déjà été envoyé, ne le renvoyez pas : "
    "préparez-le à nouveau pour les mêmes contacts, puis cliquez sur "
    "« J’ai envoyé ce message » sans l’envoyer une seconde fois."
)
PHONE_BODY = (
    "\n\nSi vous le souhaitez, vous pouvez nous communiquer votre numéro de téléphone."
)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Bounded input; the 50-recipient cap itself is checked with a clear message.
    ids: list[StrictInt] = Field(min_length=1, max_length=1000)
    limit: StrictInt = Field(ge=1, le=MAX_RECIPIENTS)
    include_phone: bool = False


class Discard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=100)


class Resume(Discard):
    pass


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=100)
    sent: Literal[True]


def mail_router(storage: SecureStorage) -> APIRouter:
    router = APIRouter()
    # token -> (expiry, email keys, phone clause). Bound to the addresses
    # actually put in Bcc, not to contact ids, so a delete, restore or reimport
    # of other contacts never voids the record of a message that was really sent.
    issued: dict[str, tuple[float, tuple[str, ...], bool]] = {}

    def forget_expired(now: float) -> None:
        for token in [t for t, item in issued.items() if item[0] < now]:
            del issued[token]

    @router.post("/api/manual-mail/prepare")
    async def prepare(request: Request) -> JSONResponse:
        try:
            selection = await payload(request, Selection)
            ids = selection.ids
            if len(ids) > MAX_RECIPIENTS:
                raise ValueError(
                    "50 destinataires au plus par message ; réduisez la sélection."
                )
            if (
                any(i <= 0 for i in ids)
                or len(set(ids)) != len(ids)
                or len(ids) > selection.limit
            ):
                raise ValueError("Sélection ou limite invalide.")
            now = time.monotonic()
            forget_expired(now)
            # One pending message per address: a second preparation would send
            # a duplicate welcome that only one record could cover (#13 review).
            pending = {key for _, keys, _ in issued.values() for key in keys}
            if len(issued) >= MAX_PENDING:
                raise ValueError(
                    "Trop de messages préparés en attente ; "
                    "enregistrez-les ou abandonnez-les."
                )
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
                    if record[0] in pending:
                        raise ValueError(
                            "Un message préparé attend déjà pour ce contact ; "
                            "enregistrez-le ou abandonnez-le."
                        )
                    if selection.include_phone and record[2].strip():
                        raise ValueError(
                            "La clause téléphone exige des contacts sans téléphone."
                        )
                    results.append((contact_id, record))
                token = secrets.token_urlsafe(32)
                keys = tuple(record[0] for _, record in results)
                issued[token] = (now + TOKEN_LIFETIME, keys, selection.include_phone)
                return message(token, keys, selection.include_phone)
        except (ValueError, StorageUnavailable) as exc:
            status = 503 if isinstance(exc, StorageUnavailable) else 400
            return JSONResponse(
                {"error": "Stockage indisponible." if status == 503 else str(exc)},
                status_code=status,
            )

    @router.post("/api/manual-mail/resume")
    async def resume(request: Request) -> JSONResponse:
        """Show a pending message again, e.g. after the page was reloaded, so it
        can still be recorded or discarded instead of staying locked."""
        try:
            body = await payload(request, Resume)
            forget_expired(time.monotonic())
            pending = issued.get(body.token)
            if not pending:
                raise ValueError(EXPIRED)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return message(body.token, pending[1], pending[2])

    @router.post("/api/manual-mail/discard")
    async def discard(request: Request) -> JSONResponse:
        """Release a prepared message the user decided not to send."""
        try:
            body = await payload(request, Discard)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({"discarded": issued.pop(body.token, None) is not None})

    @router.post("/api/manual-mail/record")
    async def record(request: Request) -> JSONResponse:
        try:
            confirmation = await payload(request, Confirmation)
            forget_expired(time.monotonic())
            pending = issued.get(confirmation.token)
            if not pending:
                raise ValueError(EXPIRED)
            recorded = 0
            with storage.open(write=True) as connection:
                migrate(connection)
                with connection:
                    for email_key in pending[1]:
                        # Looked up by address: the message reached this address
                        # even if the contact was reimported, restored or
                        # renumbered since. A send is a fact: a consent
                        # withdrawn after it does not undo it, and refusing the
                        # whole batch would invite a second welcome to the
                        # others (#32 review). Consent still governs every
                        # future preparation.
                        current = connection.execute(
                            """SELECT c.id,
                            EXISTS(SELECT 1 FROM welcome_history
                             WHERE contact_id = c.id)
                            FROM contacts c WHERE c.email_key = ?""",
                            (email_key,),
                        ).fetchone()
                        if current is None or current[1]:
                            continue  # erased since, or already recorded
                        connection.execute(
                            "INSERT INTO welcome_history (contact_id) VALUES (?)",
                            (current[0],),
                        )
                        recorded += 1
            issued.pop(confirmation.token, None)
            return JSONResponse({"recorded": recorded})
        except (ValueError, StorageUnavailable) as exc:
            status = 503 if isinstance(exc, StorageUnavailable) else 400
            return JSONResponse(
                {"error": "Stockage indisponible." if status == 503 else str(exc)},
                status_code=status,
            )

    return router


def message(token: str, keys: tuple[str, ...], include_phone: bool) -> JSONResponse:
    body = BASE_BODY.replace(
        "\n\nCordialement", (PHONE_BODY if include_phone else "") + "\n\nCordialement"
    )
    return JSONResponse(
        {"bcc": "; ".join(keys), "subject": SUBJECT, "body": body, "token": token},
        headers={"Cache-Control": "no-store"},
    )
