import base64
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_imports import row
from test_manual_mail import HEADERS, add_rows

from backend.app import create_app
from backend.backup import encrypt_backup
from backend.imports import migrate
from backend.secure_storage import SecureStorage

PASS = "phrase secrète synthétique"


def app_client(tmp_path: Path, name: str) -> tuple[SecureStorage, TestClient]:
    db, key = tmp_path / f"{name}.db", tmp_path / f"{name}.key"
    storage = SecureStorage(db, key)
    client = TestClient(create_app(db, key_file=key), base_url="http://localhost")
    return storage, client


def contacts(client: TestClient) -> dict[str, dict]:
    response = client.get("/api/contacts")
    assert response.status_code == 200
    return {item["email"]: item for item in response.json()["contacts"]}


def take_backup(client: TestClient, passphrase: str = PASS) -> bytes:
    response = client.post(
        "/api/backup", headers=HEADERS, json={"passphrase": passphrase}
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].startswith("attachment;")
    return response.content


def restore(client: TestClient, blob: bytes, passphrase: str = PASS, **extra):
    body = {
        "passphrase": passphrase,
        "backup": base64.b64encode(blob).decode(),
        "confirm": True,
    } | extra
    return client.post("/api/restore", headers=HEADERS, json=body)


def welcome(client: TestClient, ids: list[int]) -> None:
    prepared = client.post(
        "/api/manual-mail/prepare",
        headers=HEADERS,
        json={"ids": ids, "limit": 10},
    )
    assert prepared.status_code == 200
    assert client.post(
        "/api/manual-mail/record",
        headers=HEADERS,
        json={"token": prepared.json()["token"], "sent": True},
    ).json() == {"recorded": len(ids)}


def test_backup_restores_into_new_install_and_rejects_bad_input(
    tmp_path: Path,
) -> None:
    source, client = app_client(tmp_path, "source")
    add_rows(source, [row(), row("other@example.test")])
    with client:
        welcome(client, [1])
        blob = take_backup(client)
        assert client.post(
            "/api/backup", headers=HEADERS, json={"passphrase": "court"}
        ).status_code == 400
        assert client.post(
            "/api/backup",
            headers=HEADERS | {"origin": "http://evil.test"},
            json={"passphrase": PASS},
        ).status_code == 400
    assert b"example.test" not in blob
    _, target = app_client(tmp_path, "target")
    with target:
        assert restore(target, blob, "mauvaise phrase secrète").status_code == 400
        tampered = blob[:-1] + bytes([blob[-1] ^ 1])
        assert restore(target, tampered).status_code == 400
        assert restore(target, b"not a backup").status_code == 400
        costly = blob[:18] + bytes([24]) + blob[19:]
        assert "non pris en charge" in restore(target, costly).json()["error"]
        body = {"passphrase": PASS, "backup": base64.b64encode(blob).decode()}
        assert target.post(
            "/api/restore", headers=HEADERS, json=body
        ).status_code == 400
        assert contacts(target) == {}
        response = restore(target, blob)
        assert response.json() == {"restored": 2}
        restored = contacts(target)
        assert restored["demo@example.test"]["welcomed"] == 1
        assert restored["other@example.test"]["eligible"] == 1


def test_restore_keeps_later_opt_outs_welcomes_and_deletions(tmp_path: Path) -> None:
    storage, client = app_client(tmp_path, "main")
    add_rows(
        storage,
        [row(), row("other@example.test"), row("gone@example.test")],
    )
    with client:
        blob = take_backup(client)
        add_rows(storage, [row(consent="Non")])
        welcome(client, [2])
        assert client.post(
            "/api/contacts/delete",
            headers=HEADERS,
            json={"ids": [3], "confirm": True},
        ).json() == {"deleted": 1}
        add_rows(storage, [row("new@example.test", consent="Non")])
        assert restore(client, blob).json() == {"restored": 2}
        current = contacts(client)
        assert set(current) == {"demo@example.test", "other@example.test"}
        assert current["demo@example.test"]["eligible"] == 0
        assert current["other@example.test"]["welcomed"] == 1
        add_rows(storage, [row("new@example.test"), row("gone@example.test")])
        current = contacts(client)
        assert current["new@example.test"]["eligible"] == 0
        assert current["gone@example.test"]["eligible"] == 1


def test_restore_from_other_install_cannot_drop_suppressions(tmp_path: Path) -> None:
    other, other_client = app_client(tmp_path, "other")
    add_rows(other, [row("foreign@example.test")])
    with other_client:
        blob = take_backup(other_client)
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row(consent="Non")])
    with client:
        client.post(
            "/api/contacts/delete", headers=HEADERS, json={"ids": [1], "confirm": True}
        )
        response = restore(client, blob)
        assert response.status_code == 400
        assert "autre installation" in response.json()["error"]
    add_rows(storage, [row()])
    with client:
        assert contacts(client)["demo@example.test"]["eligible"] == 0


def test_restore_rejects_foreign_schema_objects(tmp_path: Path) -> None:
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    connection.execute(
        "CREATE TRIGGER t AFTER UPDATE ON contacts BEGIN SELECT 1; END"
    )
    with_trigger = connection.serialize()
    connection.execute("DROP TRIGGER t")
    connection.execute("PRAGMA user_version = 99")
    future = connection.serialize()
    connection.close()
    _, client = app_client(tmp_path, "main")
    with client:
        for image in (with_trigger, future, b"SQLite format 3\x00garbage"):
            response = restore(client, encrypt_backup(image, PASS))
            assert response.status_code == 400


@pytest.mark.parametrize(
    "tamper",
    [
        "UPDATE contacts SET opted_out = 1, eligible = 1",
        "UPDATE contacts SET email_key = 'not an address'",
        "UPDATE contact_history SET registered_at = 'x'",
        "UPDATE contact_history SET registered_at = '2025-01-01T00:00:00'",
    ],
)
def test_restore_rejects_inconsistent_content(tmp_path: Path, tamper: str) -> None:
    """#8 review: a crafted backup with a valid schema used to restore an
    opted-out contact as eligible, or break the contact list (500)."""
    storage, client = app_client(tmp_path, "source")
    add_rows(storage, [row()])
    with storage.open(write=True) as connection:
        migrate(connection)
        with connection:
            connection.execute(tamper)
        image = connection.serialize()
    _, target = app_client(tmp_path, "main")
    with target:
        response = restore(target, encrypt_backup(image, PASS))
        assert response.status_code == 400
        assert response.json() == {"error": "Sauvegarde incohérente."}
        assert target.get("/api/contacts").json()["contacts"] == []


def test_delete_erases_contact_and_keeps_suppression(tmp_path: Path) -> None:
    storage, client = app_client(tmp_path, "main")
    add_rows(
        storage,
        [row("optout@example.test", consent="Non"), row(), row("keep@example.test")],
    )
    with client:
        welcome(client, [2])
        pending = client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [3], "limit": 10},
        ).json()["token"]
        for bad in ({"ids": [1]}, {"ids": [1, 1], "confirm": True},
                    {"ids": [99], "confirm": True}):
            assert client.post(
                "/api/contacts/delete", headers=HEADERS, json=bad
            ).status_code == 400
        assert client.post(
            "/api/contacts/delete",
            headers=HEADERS,
            json={"ids": [1, 2], "confirm": True},
        ).json() == {"deleted": 2}
        assert set(contacts(client)) == {"keep@example.test"}
        # Deleting other contacts must not void a message already sent (#13).
        assert client.post(
            "/api/manual-mail/record",
            headers=HEADERS,
            json={"token": pending, "sent": True},
        ).json() == {"recorded": 1}
    with storage.open() as connection:
        image = connection.serialize()
        assert connection.execute(
            "SELECT count(*) FROM suppressions"
        ).fetchone() == (2,)
    assert b"optout@example.test" not in image
    assert b"demo@example.test" not in image
    add_rows(storage, [row("optout@example.test"), row()])
    with client:
        current = contacts(client)
        assert current["optout@example.test"]["eligible"] == 0
        assert current["demo@example.test"]["welcomed"] == 1
        assert client.post(
            "/api/manual-mail/prepare",
            headers=HEADERS,
            json={"ids": [current["demo@example.test"]["id"]], "limit": 10},
        ).status_code == 400
    with storage.open() as connection:
        assert connection.execute(
            "SELECT count(*) FROM suppressions"
        ).fetchone() == (0,)


def test_security_headers(tmp_path: Path) -> None:
    _, client = app_client(tmp_path, "main")
    with client:
        response = client.get("/health")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_scrypt_runs_outside_the_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#8 review: key derivation used to block every other request."""
    import asyncio

    import backend.maintenance_api as api

    in_loop: list[bool] = []

    def spy(function):
        def wrapper(*args):
            try:
                asyncio.get_running_loop()
                in_loop.append(True)
            except RuntimeError:
                in_loop.append(False)
            return function(*args)

        return wrapper

    monkeypatch.setattr(api, "encrypt_backup", spy(api.encrypt_backup))
    monkeypatch.setattr(api, "decrypt_backup", spy(api.decrypt_backup))
    storage, client = app_client(tmp_path, "main")
    add_rows(storage, [row()])
    with client:
        assert restore(client, take_backup(client)).status_code == 200
    assert in_loop == [False, False]
