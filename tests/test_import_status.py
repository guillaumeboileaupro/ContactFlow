"""T13: aggregate import status, without file names or contact values."""

import json
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
from test_csv_import import csv_bytes
from test_imports import row, workbook
from test_inbox import confirm, make, preview, scan

from backend.app import create_app
from backend.import_api import CONTENT_TYPE

STATUS = "/api/import/status"


def upload(client: TestClient, data: bytes) -> None:
    headers = {"origin": "http://localhost", "content-type": CONTENT_TYPE}
    token = client.post("/api/import/preview", content=data, headers=headers).json()[
        "token"
    ]
    response = client.post(
        "/api/import/confirm",
        content=data,
        headers=headers | {"x-contactflow-preview": token},
    )
    assert response.status_code == 200


def test_status_without_imports_or_inbox(tmp_path: Path) -> None:
    app = create_app(tmp_path / "db", key_file=tmp_path / "key")
    with TestClient(app, base_url="http://localhost") as client:
        response = client.get(STATUS)
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "storage": "ok",
        "imports": {"total": 0, "upload": 0, "inbox": 0},
        "last_import": None,
        "last_inbox_import": None,
        "inbox": None,
    }


def test_status_aggregates_uploads_inbox_and_errors(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    bad = row()
    bad[7] = "2025-01-01"
    (inbox / "secret-ok.csv").write_bytes(csv_bytes([row("in@example.test")]))
    (inbox / "secret-bad.csv").write_bytes(csv_bytes([bad, bad]))
    (inbox / "secret-wait.csv").write_bytes(csv_bytes([row("w@example.test")]))
    with client:
        upload(client, workbook([row(), row("other@example.test")]))
        scan(client)
        token = preview(client, "secret-ok.csv")["token"]
        assert confirm(client, "secret-ok.csv", token).status_code == 200
        status = client.get(STATUS).json()
    assert status["imports"] == {"total": 2, "upload": 1, "inbox": 1}
    assert status["last_import"]["source"] == "inbox"
    assert status["last_import"]["rows"] == 1
    assert status["last_inbox_import"]["kind"] == "csv"
    last_at = datetime.fromisoformat(status["last_inbox_import"]["at"])
    assert last_at.utcoffset() is not None
    inbox_status = status["inbox"]
    assert inbox_status["files"] == 3
    assert inbox_status["by_status"] == {
        "valid": 2,
        "invalid": 1,
        "unreadable": 0,
        "too_large": 0,
    }
    assert inbox_status["row_errors"] == 2
    assert inbox_status["awaiting_confirmation"] == 1
    assert inbox_status["already_imported"] == 1
    assert datetime.fromisoformat(inbox_status["scanned_at"]).utcoffset() is not None
    text = json.dumps(status)
    assert "secret" not in text and "example.test" not in text


def test_status_reports_unavailable_storage(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    with client:
        client.get("/health")
        (tmp_path / "key").unlink()
        status = client.get(STATUS).json()
    assert status["storage"] == "unavailable"
    assert status["imports"] is None
    assert status["inbox"]["files"] == 0
