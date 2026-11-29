"""Local, read-only MCP server exposing ContactFlow aggregate status (T10 prototype).

Standard library only. It speaks JSON-RPC 2.0 over stdio (one message per
line), opens no network port, and offers two tools without arguments:

- contactflow_health: is the local application and its storage available;
- contactflow_import_status: aggregate import counts and dates.

Least privilege: it only calls GET /health and GET /api/import/status on a
loopback address, and rebuilds every answer from an explicit allowlist of
fields, so no file name, digest or contact value can ever pass through, even
if the API changed. There is no tool to list contacts, import or send.

Usage: CONTACTFLOW_URL=http://127.0.0.1:8080 python3 tools/mcp_status.py
"""

import json
import os
import sys
from collections.abc import Callable
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlsplit

SERVER = {"name": "contactflow-status", "version": "0.1.0"}
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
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
    except ValueError:
        loopback = False
    if parts.scheme not in {"http", "https"} or not loopback or parts.path not in {
        "",
        "/",
    }:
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
            except ValueError:
                return response.status, None
        finally:
            connection.close()

    return fetch


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _text(value: Any, limit: int = 40) -> str | None:
    return value[:limit] if isinstance(value, str) else None


def _last(value: Any) -> dict | None:
    if not isinstance(value, dict):
        return None
    kind, source = value.get("kind"), value.get("source")
    return {
        "at": _text(value.get("at")),
        "kind": kind if kind in {"xlsx", "csv"} else None,
        "source": source if source in {"upload", "inbox"} else None,
        "rows": _int(value.get("rows")),
    }


def filter_status(raw: Any) -> dict:
    """Rebuild the import status from an allowlist; drop everything else."""
    raw = raw if isinstance(raw, dict) else {}
    imports = raw.get("imports") if isinstance(raw.get("imports"), dict) else None
    inbox = raw.get("inbox") if isinstance(raw.get("inbox"), dict) else None
    by_status = inbox.get("by_status") if inbox else None
    return {
        "storage": raw.get("storage") if raw.get("storage") in {"ok", "unavailable"}
        else "unknown",
        "imports": None
        if imports is None
        else {k: _int(imports.get(k)) for k in ("total", "upload", "inbox")},
        "last_import": _last(raw.get("last_import")),
        "last_inbox_import": _last(raw.get("last_inbox_import")),
        "inbox": None
        if inbox is None
        else {
            "scanned_at": _text(inbox.get("scanned_at")),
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
    if "id" not in message:
        return None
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


def result(ident: Any, value: dict) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "result": value}


def error(ident: Any, code: int, text: str) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": text}}


def serve(stdin=sys.stdin, stdout=sys.stdout, fetch: Fetch | None = None) -> None:
    if fetch is None:
        fetch = http_fetch(
            loopback_base(os.environ.get("CONTACTFLOW_URL", "http://127.0.0.1:8080"))
        )
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            answer = error(None, -32700, "Parse error")
        else:
            answer = handle(message, fetch)
        if answer is not None:
            stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
            stdout.flush()


if __name__ == "__main__":
    try:
        serve()
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None
