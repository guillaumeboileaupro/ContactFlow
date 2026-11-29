"""R06: confirmed, traced and fail-closed manual lift of an opt-out (synthetic)."""

import base64
import sqlite3
from pathlib import Path

import pytest
from test_history_guarantees import JSON, App
from test_imports import row

from backend.backup import encrypt_backup
from backend.imports import migrate
from backend.secure_storage import SecureStorage

PASS = "phrase secrète synthétique"
LIFT = "/api/contacts/opt-out/lift"


@pytest.fixture
def app(tmp_path: Path):
    instance = App(tmp_path)
    with instance.client:
        yield instance


def lift(app: App, contact_id: int, reason: str = "consent_verified", **extra):
    body = {"id": contact_id, "reason": reason, "confirm": True} | extra
    return app.client.post(LIFT, headers=JSON, json=body)


def opted_out_contact(app: App, kind: str = "xlsx") -> int:
    app.import_rows(kind, [row(consent="Non"), row("other@example.test")])
    return app.contacts()["demo@example.test"]["id"]


def test_lift_requires_confirmation_known_reason_and_opted_out_contact(
    app: App,
) -> None:
    demo = opted_out_contact(app)
    other = app.contacts()["other@example.test"]["id"]
    bad = [
        app.client.post(
            LIFT, headers=JSON, json={"id": demo, "reason": "consent_verified"}
        ),
        lift(app, demo, reason="free text"),
        lift(app, 999),
        lift(app, other),
        app.client.post(
            LIFT,
            headers=JSON | {"origin": "http://evil.test"},
            json={"id": demo, "reason": "consent_verified", "confirm": True},
        ),
    ]
    assert [r.status_code for r in bad] == [400] * 5
    assert bad[3].json()["error"] == "Ce contact n’est pas désinscrit."
    assert app.contacts()["demo@example.test"]["opted_out"] == 1


@pytest.mark.parametrize("kind", ["xlsx", "csv"])
def test_lift_is_fail_closed_until_a_later_oui_import(app: App, kind: str) -> None:
    demo = opted_out_contact(app, kind)
    assert lift(app, demo).json() == {"lifted": demo}
    contact = app.contacts()["demo@example.test"]
    assert (contact["opted_out"], contact["eligible"]) == (0, 0)
    assert contact["opt_out_lifted_at"]
    assert app.prepare([demo]).status_code == 400
    app.import_rows(kind, [row()])
    assert app.contacts()["demo@example.test"]["eligible"] == 1
    assert app.prepare([demo]).status_code == 200
    app.import_rows(kind, [row(consent="Non")])
    contact = app.contacts()["demo@example.test"]
    assert (contact["opted_out"], contact["eligible"]) == (1, 0)
    assert lift(app, demo, reason="import_error").status_code == 200
    with SecureStorage(app.db, app.key).open() as connection:
        assert connection.execute(
            "SELECT reason FROM opt_out_lifts ORDER BY id"
        ).fetchall() == [("consent_verified",), ("import_error",)]


def test_conflicting_consent_after_lift_stays_denied(app: App) -> None:
    demo = opted_out_contact(app)
    lift(app, demo)
    app.import_rows("csv", [row(), row("Demo@example.test", consent="Non")])
    assert app.contacts()["demo@example.test"]["eligible"] == 0


def test_deletion_erases_lift_records(app: App) -> None:
    demo = opted_out_contact(app)
    lift(app, demo)
    deleted = app.client.post(
        "/api/contacts/delete", headers=JSON, json={"ids": [demo], "confirm": True}
    )
    assert deleted.json() == {"deleted": 1}
    with SecureStorage(app.db, app.key).open() as connection:
        assert connection.execute("SELECT count(*) FROM opt_out_lifts").fetchone() == (
            0,
        )
        assert b"demo@example.test" not in connection.serialize()


def test_restore_never_drops_an_opt_out(app: App) -> None:
    demo = opted_out_contact(app)
    before = app.client.post("/api/backup", headers=JSON, json={"passphrase": PASS})
    lift(app, demo)
    after = app.client.post("/api/backup", headers=JSON, json={"passphrase": PASS})

    def restore(blob: bytes):
        return app.client.post(
            "/api/restore",
            headers=JSON,
            json={
                "passphrase": PASS,
                "backup": base64.b64encode(blob).decode(),
                "confirm": True,
            },
        )

    assert restore(after.content).status_code == 200
    assert app.contacts()["demo@example.test"]["opted_out"] == 0
    assert restore(before.content).status_code == 200
    assert app.contacts()["demo@example.test"]["opted_out"] == 1


def test_version_3_backup_is_migrated_on_restore(app: App) -> None:
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    connection.execute("DROP TABLE opt_out_lifts")
    connection.execute("DROP TABLE import_files")
    connection.execute("PRAGMA user_version = 3")
    blob = encrypt_backup(connection.serialize(), PASS)
    connection.close()
    response = app.client.post(
        "/api/restore",
        headers=JSON,
        json={
            "passphrase": PASS,
            "backup": base64.b64encode(blob).decode(),
            "confirm": True,
        },
    )
    assert response.json() == {"restored": 0}
    with SecureStorage(app.db, app.key).open() as stored:
        assert stored.execute("PRAGMA user_version").fetchone() == (5,)
