"""T09: scheduled validation of inbox files, confirmed import, idempotency."""

import logging
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_csv_import import csv_bytes
from test_imports import row, workbook

from backend.app import create_app
from backend.import_api import CONTENT_TYPE
from backend.imports import MAX_FILE
from backend.inbox import Inbox
from backend.secure_storage import SecureStorage

JSON = {"origin": "http://localhost", "content-type": "application/json"}


def make(tmp_path: Path, interval: float = 0) -> tuple[Path, TestClient, SecureStorage]:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    db, key = tmp_path / "db", tmp_path / "key"
    app = create_app(db, key_file=key, inbox_dir=inbox, inbox_interval=interval)
    return inbox, TestClient(app, base_url="http://localhost"), SecureStorage(db, key)


def scan(client: TestClient) -> dict[str, dict]:
    response = client.post("/api/inbox/scan", headers=JSON, json={})
    assert response.status_code == 200
    return {item["name"]: item for item in response.json()["files"]}


def preview(client: TestClient, name: str) -> dict:
    return client.post("/api/inbox/preview", headers=JSON, json={"name": name}).json()


def confirm(client: TestClient, name: str, token: str):
    return client.post(
        "/api/inbox/confirm",
        headers=JSON,
        json={"name": name, "token": token, "confirm": True},
    )


def history_rows(storage: SecureStorage) -> int:
    with storage.open() as connection:
        return connection.execute("SELECT count(*) FROM contact_history").fetchone()[0]


def fail_reading(monkeypatch: pytest.MonkeyPatch, names: set[str]) -> None:
    """Make some files unreadable, also when the tests run as root (Docker)."""
    original = Inbox._read_bytes

    def read(self: Inbox, name: str) -> bytes:
        if name in names:
            raise PermissionError(name)
        return original(self, name)

    monkeypatch.setattr(Inbox, "_read_bytes", read)


def test_scan_reports_status_and_ignores_other_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "a.xlsx").write_bytes(workbook([row()]))
    (inbox / "b.csv").write_bytes(csv_bytes([row(), row("x@example.test")]))
    bad = row()
    bad[7] = "2025-01-01"
    (inbox / "c.csv").write_bytes(csv_bytes([bad]))
    (inbox / "d.csv").write_bytes(b"x" * (MAX_FILE + 1))
    (inbox / "e.csv").write_bytes(csv_bytes([row()]))
    fail_reading(monkeypatch, {"e.csv"})
    (inbox / ".hidden.csv").write_bytes(csv_bytes([row()]))
    (inbox / "notes.txt").write_text("ignored")
    os.symlink(inbox / "b.csv", inbox / "link.csv")
    with client:
        files = scan(client)
    assert sorted(files) == ["a.xlsx", "b.csv", "c.csv", "d.csv", "e.csv"]
    assert {n: f["status"] for n, f in files.items()} == {
        "a.xlsx": "valid",
        "b.csv": "valid",
        "c.csv": "invalid",
        "d.csv": "too_large",
        "e.csv": "unreadable",
    }
    assert (files["b.csv"]["rows"], files["c.csv"]["errors"]) == (2, 1)
    assert all(f["imported_at"] is None for f in files.values())


def test_unreadable_file_is_retried_on_next_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "late.csv").write_bytes(csv_bytes([row()]))
    with client:
        with monkeypatch.context() as patch:
            fail_reading(patch, {"late.csv"})
            assert scan(client)["late.csv"]["status"] == "unreadable"
        assert scan(client)["late.csv"]["status"] == "valid"


def test_nothing_is_imported_without_confirmation(tmp_path: Path) -> None:
    inbox, client, storage = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        scan(client)
        assert preview(client, "a.csv")["token"]
        assert client.get("/api/contacts").json()["contacts"] == []


def test_confirm_checks_token_name_and_unchanged_file(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    (inbox / "b.csv").write_bytes(csv_bytes([row("b@example.test")]))
    with client:
        scan(client)
        token = preview(client, "a.csv")["token"]
        assert confirm(client, "b.csv", token).status_code == 400
        assert confirm(client, "a.csv", "x" * 40).status_code == 400
        assert confirm(client, "../a.csv", token).status_code == 400
        (inbox / "a.csv").write_bytes(csv_bytes([row(consent="Non")]))
        changed = confirm(client, "a.csv", token)
        expected = "Le fichier a changé depuis la prévisualisation."
        assert changed.json()["error"] == expected
        assert client.post(
            "/api/inbox/preview",
            headers=JSON | {"origin": "http://evil.test"},
            json={"name": "a.csv"},
        ).status_code == 400
        assert client.get("/api/contacts").json()["contacts"] == []


def test_confirmed_import_is_idempotent_and_marked(tmp_path: Path) -> None:
    inbox, client, storage = make(tmp_path)
    data = csv_bytes([row(), row("other@example.test")])
    (inbox / "a.csv").write_bytes(data)
    with client:
        scan(client)
        first = confirm(client, "a.csv", preview(client, "a.csv")["token"])
        assert first.json() == {"imported": 2, "new": 2, "changed": 0, "unchanged": 0}
        assert scan(client)["a.csv"]["imported_at"]
        again = confirm(client, "a.csv", preview(client, "a.csv")["token"])
        assert again.json() == {"imported": 2, "new": 0, "changed": 0, "unchanged": 2}
    assert history_rows(storage) == 2


def test_uploaded_file_is_reported_as_imported_in_the_inbox(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path)
    data = workbook([row()])
    (inbox / "same.xlsx").write_bytes(data)
    headers = {"origin": "http://localhost", "content-type": CONTENT_TYPE}
    with client:
        token = client.post(
            "/api/import/preview", content=data, headers=headers
        ).json()["token"]
        client.post(
            "/api/import/confirm",
            content=data,
            headers=headers | {"x-contactflow-preview": token},
        )
        assert scan(client)["same.xlsx"]["imported_at"]


def test_logs_hold_counts_only(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    inbox, client, _ = make(tmp_path)
    (inbox / "secret-name.csv").write_bytes(csv_bytes([row()]))
    caplog.set_level(logging.INFO, logger="backend.inbox")
    with client:
        scan(client)
        confirm(client, "secret-name.csv", preview(client, "secret-name.csv")["token"])
    text = caplog.text
    assert "Inbox scan: 1 file(s), 1 valid" in text
    assert "Inbox import: 1 row(s), 1 new" in text
    assert "secret-name" not in text and "example.test" not in text


def test_scheduled_scan_runs_without_a_request(tmp_path: Path) -> None:
    inbox, client, _ = make(tmp_path, interval=0.05)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        deadline = time.monotonic() + 3
        listing = {}
        while time.monotonic() < deadline and not listing.get("files"):
            time.sleep(0.05)
            listing = client.get("/api/inbox").json()
        assert [f["status"] for f in listing["files"]] == ["valid"]
        assert listing["scanned_at"]


def test_inbox_endpoints_absent_without_folder(tmp_path: Path) -> None:
    app = create_app(tmp_path / "db", key_file=tmp_path / "key")
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/inbox").status_code == 404


def test_one_failing_file_does_not_stop_the_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import backend.inbox as inbox_module

    inbox, client, _ = make(tmp_path)
    (inbox / "a-private-name.csv").write_bytes(csv_bytes([row()]))
    (inbox / "b.csv").write_bytes(csv_bytes([row("b@example.test")]))
    original = inbox_module.parse

    def parse(kind: str, data: bytes):
        if b"demo@" in data:
            raise TypeError("unexpected parser failure")
        return original(kind, data)

    monkeypatch.setattr(inbox_module, "parse", parse)
    caplog.set_level(logging.INFO, logger="backend.inbox")
    with client:
        files = scan(client)
    assert {n: f["status"] for n, f in files.items()} == {
        "a-private-name.csv": "invalid",
        "b.csv": "valid",
    }
    assert "a-private-name" not in caplog.text


def test_preview_tokens_are_capped(tmp_path: Path) -> None:
    from backend.inbox import MAX_TOKENS

    inbox, client, _ = make(tmp_path)
    (inbox / "a.csv").write_bytes(csv_bytes([row()]))
    with client:
        scan(client)
        tokens = [preview(client, "a.csv")["token"] for _ in range(MAX_TOKENS + 1)]
        assert confirm(client, "a.csv", tokens[0]).status_code == 400
        assert confirm(client, "a.csv", tokens[-1]).status_code == 200
