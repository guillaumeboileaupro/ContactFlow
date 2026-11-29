"""T10 prototype: local read-only MCP status server (synthetic data only)."""

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_csv_import import csv_bytes
from test_imports import row
from test_inbox import confirm, make, preview, scan

from tools.mcp_status import filter_status, handle, loopback_base

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "mcp_status.py"


def client_fetch(client: TestClient):
    def fetch(path: str):
        response = client.get(path)
        return response.status_code, response.json()

    return fetch


def call(fetch, name: str, arguments=None) -> dict:
    params = {"name": name} | ({} if arguments is None else {"arguments": arguments})
    return handle(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}, fetch
    )


def test_tools_expose_aggregates_from_the_real_api(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "private-name.csv").write_bytes(csv_bytes([row()]))
    with client:
        scan(client)
        confirm(
            client, "private-name.csv", preview(client, "private-name.csv")["token"]
        )
        fetch = client_fetch(client)
        listed = handle({"jsonrpc": "2.0", "id": 0, "method": "tools/list"}, fetch)
        status = call(fetch, "contactflow_import_status")
        health = call(fetch, "contactflow_health")
    assert [t["name"] for t in listed["result"]["tools"]] == [
        "contactflow_health",
        "contactflow_import_status",
    ]
    text = status["result"]["content"][0]["text"]
    payload = json.loads(text)
    assert payload["imports"] == {"total": 1, "upload": 0, "inbox": 1}
    assert payload["last_inbox_import"]["rows"] == 1
    assert "private-name" not in text and "example.test" not in text
    assert json.loads(health["result"]["content"][0]["text"]) == {"application": "ok"}


def test_allowlist_drops_unexpected_fields() -> None:
    leaked = {
        "storage": "ok",
        "contacts": [{"email": "leak@example.test"}],
        "imports": {"total": 1, "upload": 1, "inbox": 0, "names": ["x.csv"]},
        "last_import": {
            "at": "2026-01-01T00:00:00+00:00",
            "kind": "csv",
            "source": "upload",
            "rows": 2,
            "file": "secret.csv",
        },
        "last_inbox_import": "leak@example.test",
        "inbox": {
            "files": 1,
            "by_status": {"valid": 1, "email": 3},
            "names": ["secret.csv"],
            "folder_error": "yes",
        },
    }
    text = json.dumps(filter_status(leaked))
    assert "leak" not in text and "secret" not in text and "names" not in text
    assert filter_status(leaked)["inbox"]["folder_error"] is False
    assert filter_status(None)["storage"] == "unknown"


def test_protocol_errors_and_no_arguments() -> None:
    def fetch(path):  # never reached for invalid calls
        raise AssertionError(path)

    unknown = call(fetch, "list_contacts")
    assert unknown["error"]["code"] == -32602
    with_args = call(fetch, "contactflow_health", {"email": "x"})
    assert with_args["error"]["code"] == -32602
    method = handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"}, fetch)
    assert method["error"]["code"] == -32601
    assert (
        handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, fetch) is None
    )
    init = handle(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        },
        fetch,
    )
    assert init["result"]["protocolVersion"] == "2024-11-05"
    assert init["result"]["capabilities"] == {"tools": {"listChanged": False}}


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.10:8080",
        "http://example.test",
        "ftp://127.0.0.1",
        "http://127.0.0.1:8080/api",
    ],
)
def test_only_loopback_addresses_are_accepted(url: str) -> None:
    with pytest.raises(ValueError):
        loopback_base(url)
    assert loopback_base("http://127.0.0.1:8080") == "http://127.0.0.1:8080"
    assert loopback_base("http://localhost:9") == "http://localhost:9"


class FakeContactFlow(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - http.server API
        bodies = {
            "/health": {"status": "ok"},
            "/api/import/status": {"storage": "ok", "secret": "leak@example.test"},
        }
        body = json.dumps(bodies.get(self.path, {})).encode()
        self.send_response(200 if self.path in bodies else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_stdio_transport_end_to_end() -> None:
    server = HTTPServer(("127.0.0.1", 0), FakeContactFlow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "contactflow_import_status", "arguments": {}},
        },
    ]
    stdin = "\n".join(json.dumps(m) for m in messages) + "\nnot json\n"
    try:
        done = subprocess.run(  # noqa: S603 - fixed local script
            [sys.executable, str(SCRIPT)],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=20,
            env={"CONTACTFLOW_URL": f"http://127.0.0.1:{server.server_port}"},
            check=True,
        )
    finally:
        server.shutdown()
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert [a.get("id") for a in answers] == [1, 2, None]
    assert answers[0]["result"]["serverInfo"]["name"] == "contactflow-status"
    assert "leak" not in answers[1]["result"]["content"][0]["text"]
    assert answers[2]["error"]["code"] == -32700


def test_refuses_to_start_on_a_remote_url() -> None:
    done = subprocess.run(  # noqa: S603 - fixed local script
        [sys.executable, str(SCRIPT)],
        input="",
        capture_output=True,
        text=True,
        timeout=20,
        env={"CONTACTFLOW_URL": "http://192.168.1.10:8080"},
    )
    assert done.returncode == 2
    assert "loopback" in done.stderr
