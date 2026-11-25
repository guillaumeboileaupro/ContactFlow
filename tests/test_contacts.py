from pathlib import Path

from fastapi.testclient import TestClient
from test_imports import row, workbook

from backend.app import create_app
from backend.imports import migrate, parse_workbook, save_import
from backend.secure_storage import SecureStorage


def test_contacts_latest_history_and_fail_closed(tmp_path: Path) -> None:
    database, key = tmp_path / "data", tmp_path / "key"
    storage = SecureStorage(database, key)
    with storage.open(write=True) as connection:
        migrate(connection)
        rows, errors = parse_workbook(
            workbook([row(consent="Non"), row("other@example.test")])
        )
        assert not errors
        save_import(connection, rows)
        later, errors = parse_workbook(workbook([row(consent="Oui")]))
        assert not errors
        save_import(connection, later)
    with TestClient(
        create_app(database, key_file=key), base_url="http://localhost"
    ) as client:
        response = client.get("/api/contacts")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        contacts = response.json()["contacts"]
        assert len(contacts) == 2
        assert {c["email"]: c["eligible"] for c in contacts} == {
            "demo@example.test": 0,
            "other@example.test": 1,
        }
        key.unlink()
        assert client.get("/api/contacts").status_code == 503


def test_empty_contacts(tmp_path: Path) -> None:
    app = create_app(tmp_path / "data", key_file=tmp_path / "key")
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/contacts").json() == {"contacts": []}
