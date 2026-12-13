"""Local, read-only MCP server exposing ContactFlow aggregate status (T10 prototype).

Standard library only. It speaks JSON-RPC 2.0 over stdio (one message per
line), opens no network port, and offers two tools without arguments:

- contactflow_health: is the local application and its storage available;
- contactflow_import_status: aggregate import counts and dates.

Least privilege: it only calls GET /health and GET /api/import/status on a
loopback address, and rebuilds every answer from an explicit allowlist of
fields: counts must be integers, labels must belong to a closed set and dates
must be strict ISO 8601 timestamps, so free text such as a file name, digest or
contact value cannot pass through, even if the API changed. A value of an
unexpected type becomes null. There is no tool to list contacts, import or send.

Usage: CONTACTFLOW_URL=http://127.0.0.1:8080 python3 tools/mcp_status.py
"""

import json
import os
import re
import sys
from collections.abc import Callable, Iterable
from datetime import datetime
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import ip_address
from typing import Any, BinaryIO, TextIO
from urllib.parse import urlsplit

SERVER = {"name": "contactflow-status", "version": "0.1.0"}
# 2025-03-26 is not offered: it requires JSON-RPC batches, which this
# prototype does not implement (batches were dropped again in 2025-06-18).
PROTOCOL_VERSIONS = ("2025-06-18", "2024-11-05")
MAX_LINE = 65_536  # bytes
ISO_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})",
    re.ASCII,
)
INBOX_STATUSES = ("valid", "invalid", "unreadable", "too_large")
EMPTY_INPUT = {"type": "object", "properties": {}, "additionalProperties": False}
TOOLS = [
    {
        "name": "contactflow_health",
        "description": "Disponibilité de l’application ContactFlow locale et de "
        "son stockage chiffré. Aucune donnée de contact.",
        "inputSchema": EMPTY_INPUT,
    },
    {
        "name": "contactflow_import_status",
        "description": "État agrégé des imports ContactFlow : nombres et dates "
        "seulement, sans nom de fichier ni donnée de contact.",
        "inputSchema": EMPTY_INPUT,
    },
]

Fetch = Callable[[str], tuple[int, Any]]


def loopback_base(url: str) -> str:
    """Accept only http(s) URLs on a loopback address; refuse anything else."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    try:
        loopback = host == "localhost" or ip_address(host).is_loopback
        port_ok = parts.port is None or parts.port > 0
    except ValueError:  # not an IP address, or a port out of range
        loopback = port_ok = False
    if (
        parts.scheme not in {"http", "https"}
        or not loopback
        or not port_ok
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
        or parts.username is not None
    ):
        raise ValueError("CONTACTFLOW_URL doit désigner une adresse loopback.")
    return f"{parts.scheme}://{parts.netloc}"


def http_fetch(base: str) -> Fetch:
    """GET JSON from the loopback base only; HTTP(S) is the only scheme possible."""
    parts = urlsplit(base)
    connection_type = HTTPSConnection if parts.scheme == "https" else HTTPConnection

    def fetch(path: str) -> tuple[int, Any]:
        connection = connection_type(parts.hostname, parts.port, timeout=5)
        try:
            connection.request("GET", path, headers={"Accept": "application/json"})
            response = connection.getresponse()
            data = response.read(1_000_000)
            try:
                return response.status, json.loads(data)
            except (ValueError, RecursionError):
                return response.status, None
        finally:
            connection.close()

    return fetch


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _choice(value: Any, allowed: Iterable[str]) -> str | None:
    # Type check first: a list or dict in a set membership test raises TypeError.
    return value if isinstance(value, str) and value in allowed else None


def _timestamp(value: Any) -> str | None:
    """Pass only a strict ISO 8601 timestamp; any other text becomes null."""
    if not isinstance(value, str) or not ISO_TIMESTAMP.fullmatch(value):
        return None
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return None
    return value


def _last(value: Any) -> dict | None:
    if not isinstance(value, dict):
        return None
    return {
        "at": _timestamp(value.get("at")),
        "kind": _choice(value.get("kind"), {"xlsx", "csv"}),
        "source": _choice(value.get("source"), {"upload", "inbox"}),
        "rows": _int(value.get("rows")),
    }


def filter_status(raw: Any) -> dict:
    """Rebuild the import status from an allowlist; drop everything else."""
    raw = raw if isinstance(raw, dict) else {}
    imports = raw.get("imports") if isinstance(raw.get("imports"), dict) else None
    inbox = raw.get("inbox") if isinstance(raw.get("inbox"), dict) else None
    by_status = inbox.get("by_status") if inbox else None
    return {
        "storage": _choice(raw.get("storage"), {"ok", "unavailable"}) or "unknown",
        "imports": None
        if imports is None
        else {k: _int(imports.get(k)) for k in ("total", "upload", "inbox")},
        "last_import": _last(raw.get("last_import")),
        "last_inbox_import": _last(raw.get("last_inbox_import")),
        "inbox": None
        if inbox is None
        else {
            "scanned_at": _timestamp(inbox.get("scanned_at")),
            "folder_error": inbox.get("folder_error") is True,
            "files": _int(inbox.get("files")),
            "by_status": {
                s: _int(by_status.get(s)) if isinstance(by_status, dict) else None
                for s in INBOX_STATUSES
            },
            "row_errors": _int(inbox.get("row_errors")),
            "awaiting_confirmation": _int(inbox.get("awaiting_confirmation")),
            "already_imported": _int(inbox.get("already_imported")),
        },
    }


def call_tool(name: str, fetch: Fetch) -> tuple[dict, bool]:
    if name == "contactflow_health":
        status, body = fetch("/health")
        ok = status == 200 and isinstance(body, dict) and body.get("status") == "ok"
        return {"application": "ok" if ok else "unavailable"}, False
    if name == "contactflow_import_status":
        status, body = fetch("/api/import/status")
        if status != 200:
            return {"error": "ContactFlow indisponible."}, True
        return filter_status(body), False
    raise KeyError(name)


def handle(message: Any, fetch: Fetch) -> dict | None:
    """Answer one JSON-RPC message; notifications get no answer."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return error(None, -32600, "Invalid Request")
    method, ident = message.get("method"), message.get("id")
    if "method" not in message and ("result" in message or "error" in message):
        return None  # a response from the client: this server sends no request
    if isinstance(method, str) and "id" not in message:
        return None  # notification
    if not isinstance(method, str) or not _valid_id(ident):
        return error(ident if _valid_id(ident) else None, -32600, "Invalid Request")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return result(
            ident,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER,
                "instructions": "Outils en lecture seule : agrégats ContactFlow, "
                "sans donnée de contact.",
            },
        )
    if method == "ping":
        return result(ident, {})
    if method == "tools/list":
        return result(ident, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if params.get("arguments") not in (None, {}):
            return error(ident, -32602, "Ces outils ne prennent aucun argument.")
        try:
            payload, failed = call_tool(name, fetch)
        except KeyError:
            return error(ident, -32602, "Outil inconnu.")
        except (HTTPException, OSError, ValueError):
            payload, failed = {"error": "ContactFlow injoignable."}, True
        text = json.dumps(payload, ensure_ascii=False)
        return result(
            ident, {"content": [{"type": "text", "text": text}], "isError": failed}
        )
    return error(ident, -32601, "Method not found")


def _valid_id(ident: Any) -> bool:
    # MCP request ids are strings or integers, never null.
    return isinstance(ident, str) or _int(ident) is not None


def result(ident: Any, value: dict) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "result": value}


def error(ident: Any, code: int, text: str) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": text}}


def parse(line: bytes) -> Any:
    """Decode one message; every malformed input raises ValueError."""
    try:
        return json.loads(line.decode("utf-8"))
    except RecursionError:  # nesting too deep; not a ValueError
        raise ValueError("nesting") from None


def serve(
    stdin: BinaryIO | None = None,
    stdout: TextIO | None = None,
    fetch: Fetch | None = None,
) -> None:
    # Bytes in, ASCII out: no input can fail in the stream layer, outside the
    # error handling below.
    stdin = sys.stdin.buffer if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    if fetch is None:
        fetch = http_fetch(
            loopback_base(os.environ.get("CONTACTFLOW_URL", "http://127.0.0.1:8080"))
        )
    while line := stdin.readline(MAX_LINE + 1):
        if len(line) > MAX_LINE and not line.endswith(b"\n"):
            while (rest := stdin.readline(MAX_LINE)) and not rest.endswith(b"\n"):
                pass  # discard the oversized message without buffering it
            answer = error(None, -32600, "Message trop long.")
        elif not line.strip():
            continue
        else:
            try:
                message = parse(line)
            except ValueError:
                answer = error(None, -32700, "Parse error")
            else:
                answer = handle(message, fetch)
        if answer is not None:
            # ASCII escapes: an id may hold a lone surrogate, unencodable in UTF-8.
            stdout.write(json.dumps(answer) + "\n")
            stdout.flush()


if __name__ == "__main__":
    try:
        serve()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None
