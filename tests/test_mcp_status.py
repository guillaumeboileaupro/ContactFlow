"""T10 prototype: local read-only MCP status server (synthetic data only)."""

import io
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

from tools.mcp_status import (
    MAX_LINE,
    filter_status,
    handle,
    http_fetch,
    loopback_base,
    serve,
)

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
        "http://127.0.0.1:99999",
        "http://127.0.0.1:0",
        "http://127.0.0.1:port",
        "http://127.0.0.1:8080?x=1",
        "http://user@127.0.0.1:8080",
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


# Regression tests for the post-merge review of #24 (synthetic data only).

ODD_VALUES = [["ok"], {"ok": 1}, 1.5, True, None, 3]


@pytest.mark.parametrize("odd", ODD_VALUES)
def test_unexpected_value_types_become_null_without_crashing(odd) -> None:
    raw = {
        "storage": odd,
        "imports": {"total": odd, "upload": odd, "inbox": odd},
        "last_import": {"at": odd, "kind": odd, "source": odd, "rows": odd},
        "last_inbox_import": odd,
        "inbox": {"scanned_at": odd, "by_status": odd, "files": odd},
    }
    status = filter_status(raw)
    assert status["storage"] == "unknown"
    assert status["last_import"]["kind"] is None
    assert status["last_import"]["source"] is None
    answer = call(lambda path: (200, raw), "contactflow_import_status")
    assert answer["result"]["isError"] is False


@pytest.mark.parametrize(
    "value",
    [
        "Jean.Dupont@example.org.xlsx",
        "2026-01-01T00:00:00+00:00 leak@example.test",
        "2026-13-01T00:00:00+00:00",
        "2026-01-01",
        "２０２６-01-01T00:00:00+00:00",
    ],
)
def test_dates_must_be_strict_iso_timestamps(value: str) -> None:
    raw = {"last_import": {"at": value}, "inbox": {"scanned_at": value}}
    status = filter_status(raw)
    assert status["last_import"]["at"] is None
    assert status["inbox"]["scanned_at"] is None


def test_real_timestamp_formats_pass_unchanged() -> None:
    for value in ("2026-01-01T00:00:00+00:00", "2026-01-01T10:20:30.123456+00:00"):
        raw = {"last_import": {"at": value}, "inbox": {"scanned_at": value}}
        status = filter_status(raw)
        assert status["last_import"]["at"] == status["inbox"]["scanned_at"] == value


def initialize(version: str) -> str:
    message = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": version},
    }
    return handle(message, None)["result"]["protocolVersion"]


def test_batch_revision_is_not_negotiated() -> None:
    # 2025-03-26 requires JSON-RPC batches, which the prototype refuses.
    assert initialize("2025-03-26") == "2025-06-18"
    batch = handle([{"jsonrpc": "2.0", "id": 1, "method": "ping"}], None)
    assert batch["error"]["code"] == -32600


def test_json_rpc_edge_cases() -> None:
    def ask(message):
        return handle({"jsonrpc": "2.0"} | message, None)

    assert ask({"id": 5, "result": {}}) is None  # a client response
    assert ask({"id": 5, "error": {"code": 1, "message": "x"}}) is None
    assert ask({"id": None, "method": "ping"})["error"]["code"] == -32600
    assert ask({"id": True, "method": "ping"})["error"] == {
        "code": -32600,
        "message": "Invalid Request",
    }
    missing = ask({"id": 6})
    assert (missing["id"], missing["error"]["code"]) == (6, -32600)
    assert ask({"id": 7, "method": ["ping"]})["error"]["code"] == -32600
    assert ask({"id": "a", "method": "ping"}) == {
        "jsonrpc": "2.0",
        "id": "a",
        "result": {},
    }


def test_oversized_line_is_refused_and_the_next_message_still_answered() -> None:
    ping = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"})
    huge = '{"jsonrpc": "2.0", "id": 1, "method": "' + "x" * (3 * MAX_LINE) + '"}'
    stdout = io.StringIO()
    stdin = io.BytesIO(f"{huge}\n{ping}\n".encode())
    serve(stdin, stdout, fetch=lambda path: (0, None))
    answers = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert answers[0]["error"]["code"] == -32600
    assert answers[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}


# Regression tests for the review of #38: these lines used to stop the server.


@pytest.mark.parametrize(
    ("line", "ident", "code"),
    [
        (b"[" * 60_000, None, -32700),
        (b'\xff\xfe{"x"', None, -32700),
        (b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping"}', "\ud800", None),
        (b'{"jsonrpc":"2.0"}', None, -32600),
        # 64 KiB are bytes: this line is half as many characters.
        ("é".encode() * (MAX_LINE // 2 + 1), None, -32600),
    ],
    ids=["nesting", "utf-8", "surrogate", "no-method", "multibyte"],
)
def test_hostile_lines_never_stop_the_server(line, ident, code) -> None:
    ping = b'{"jsonrpc":"2.0","id":2,"method":"ping"}'
    done = subprocess.run(  # noqa: S603 - fixed local script, real byte streams
        [sys.executable, str(SCRIPT)],
        input=line + b"\n" + ping + b"\n",
        capture_output=True,
        timeout=20,
        # Strict text streams, as in a usual UTF-8 locale; an empty environment
        # would make Python lenient and hide the defect.
        env={
            "CONTACTFLOW_URL": "http://127.0.0.1:9",
            "PYTHONIOENCODING": "utf-8:strict",
        },
    )
    assert (done.returncode, done.stderr) == (0, b"")
    first, second = (json.loads(answer) for answer in done.stdout.splitlines())
    assert first["id"] == ident
    assert first.get("error", {}).get("code") == code
    assert second == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_deeply_nested_api_answer_is_not_fatal() -> None:
    class Nested(FakeContactFlow):
        def do_GET(self):  # noqa: N802 - http.server API
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"[" * 100_000)

    server = HTTPServer(("127.0.0.1", 0), Nested)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        fetch = http_fetch(f"http://127.0.0.1:{server.server_port}")
        assert fetch("/health") == (200, None)
        health = call(fetch, "contactflow_health")
    finally:
        server.shutdown()
        server.server_close()
    assert "unavailable" in health["result"]["content"][0]["text"]
