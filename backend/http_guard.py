"""Same-origin JSON request validation shared by state-changing endpoints."""

from urllib.parse import urlsplit

from fastapi import Request
from pydantic import BaseModel, ValidationError

DEFAULT_LIMIT = 16384


def check_origin(request: Request) -> None:
    origin = urlsplit(request.headers.get("origin", ""))
    if (
        origin.scheme not in {"http", "https"}
        or origin.netloc != request.headers.get("host")
        or origin.path
        or origin.query
        or origin.fragment
    ):
        raise ValueError("Origine non autorisée.")


async def payload[Model: BaseModel](
    request: Request, schema: type[Model], limit: int = DEFAULT_LIMIT
) -> Model:
    check_origin(request)
    if request.headers.get("content-type") != "application/json":
        raise ValueError("Type de requête incorrect.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            raise ValueError("Requête trop volumineuse.")
    try:
        return schema.model_validate_json(data)
    except ValidationError:
        raise ValueError("Requête invalide.") from None
