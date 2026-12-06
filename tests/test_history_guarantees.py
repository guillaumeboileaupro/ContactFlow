"""T12: history, opt-outs, manual confirmation and duplicate prevention hold
for both import formats (XLSX and CSV), through the HTTP API. Synthetic data."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_csv_import import csv_bytes
from test_imports import row, workbook

from backend.app import create_app
from backend.csv_import import CSV_CONTENT_TYPE
from backend.import_api import CONTENT_TYPE
from backend.secure_storage import SecureStorage

JSON = {"origin": "http://localhost", "content-type": "application/json"}
FORMATS = {
    "xlsx": (CONTENT_TYPE, workbook),
    "csv": (CSV_CONTENT_TYPE, csv_bytes),
}


class App:
    def __init__(self, tmp_path: Path):
        self.db, self.key = tmp_path / "db", tmp_path / "key"
        self.client = TestClient(
            create_app(self.db, key_file=self.key), base_url="http://localhost"
        )

    def import_rows(self, kind: str, rows: list[list[str]]) -> None:
        content_type, build = FORMATS[kind]
        data = build(rows)
        headers = {"origin": "http://localhost", "content-type": content_type}
        preview = self.client.post("/api/import/preview", content=data, headers=headers)
        body = preview.json()
        assert body["errors"] == [], body
        confirmed = self.client.post(
            "/api/import/confirm",
            content=data,
            headers=headers | {"x-contactflow-preview": body["token"]},
        )
        assert confirmed.status_code == 200, confirmed.json()

    def contacts(self) -> dict[str, dict]:
        items = self.client.get("/api/contacts").json()["contacts"]
        return {item["email"].casefold(): item for item in items}

    def prepare(self, ids: list[int]):
        return self.client.post(
            "/api/manual-mail/prepare", headers=JSON, json={"ids": ids, "limit": 50}
        )

    def record(self, token: str):
        return self.client.post(
            "/api/manual-mail/record", headers=JSON, json={"token": token, "sent": True}
        )

    def history_count(self) -> int:
        with SecureStorage(self.db, self.key).open() as connection:
            query = "SELECT count(*) FROM contact_history"
            return connection.execute(query).fetchone()[0]


@pytest.fixture
def app(tmp_path: Path):
    instance = App(tmp_path)
    with instance.client:
        yield instance


ORDERS = [("xlsx", "csv"), ("csv", "xlsx"), ("csv", "csv")]


@pytest.mark.parametrize(("first", "second"), ORDERS)
def test_opt_out_persists_across_formats(app: App, first: str, second: str) -> None:
    app.import_rows(first, [row(consent="Non")])
    app.import_rows(second, [row(consent="Oui")])
    contact = app.contacts()["demo@example.test"]
    assert contact["eligible"] == 0
    assert app.prepare([contact["id"]]).status_code == 400


@pytest.mark.parametrize(("first", "second"), ORDERS)
def test_history_accumulates_and_latest_version_is_shown(
    app: App, first: str, second: str
) -> None:
    older = row()
    newer = row()
    newer[1] = "nouveau-pseudo"
    app.import_rows(first, [older])
    app.import_rows(second, [newer])
    contacts = app.contacts()
    assert len(contacts) == 1
    assert contacts["demo@example.test"]["pseudo"] == "nouveau-pseudo"
    assert app.history_count() == 2


@pytest.mark.parametrize(("first", "second"), ORDERS)
def test_recorded_welcome_survives_reimport_and_blocks_duplicates(
    app: App, first: str, second: str
) -> None:
    app.import_rows(first, [row(), row("other@example.test")])
    ids = [c["id"] for c in app.contacts().values()]
    token = app.prepare(ids[:1]).json()["token"]
    assert app.record(token).json() == {"recorded": 1}
    app.import_rows(second, [row(), row("other@example.test")])
    contacts = app.contacts()
    welcomed = [c for c in contacts.values() if c["welcomed"] == 1]
    assert len(welcomed) == 1 and welcomed[0]["id"] == ids[0]
    assert app.prepare(ids[:1]).status_code == 400
    assert app.prepare(ids).status_code == 400
    assert app.prepare(ids[1:]).status_code == 200


@pytest.mark.parametrize("kind", ["xlsx", "csv"])
def test_case_variants_and_conflicting_consent_in_one_file(app: App, kind: str) -> None:
    app.import_rows(
        kind, [row("Demo@Example.test"), row("demo@example.test", consent="Non")]
    )
    contacts = app.contacts()
    assert list(contacts) == ["demo@example.test"]
    assert contacts["demo@example.test"]["eligible"] == 0
    before = app.history_count()
    app.import_rows(
        kind, [row("Demo@Example.test"), row("demo@example.test", consent="Non")]
    )
    assert app.history_count() == before == 1


@pytest.mark.parametrize("kind", ["xlsx", "csv"])
def test_reimport_between_preparation_and_confirmation(app: App, kind: str) -> None:
    app.import_rows(kind, [row(), row("other@example.test")])
    first, second = (c["id"] for c in app.contacts().values())
    kept = app.prepare([first]).json()["token"]
    withdrawn = app.prepare([second]).json()["token"]
    app.import_rows(kind, [row(), row("other@example.test", consent="Non")])
    assert app.record(kept).json() == {"recorded": 1}
    # A send made before the withdrawal is still recorded (#32 review); the
    # contact stays excluded from any new preparation.
    assert app.record(withdrawn).json() == {"recorded": 1}
    other = app.contacts()["other@example.test"]
    assert (other["eligible"], other["welcomed"]) == (0, 1)
    assert app.prepare([second]).status_code == 400


@pytest.mark.parametrize("kind", ["xlsx", "csv"])
def test_deleted_contact_keeps_opt_out_and_welcome_on_reimport(
    app: App, kind: str
) -> None:
    app.import_rows(kind, [row(), row("optout@example.test", consent="Non")])
    contacts = app.contacts()
    demo = contacts["demo@example.test"]["id"]
    optout = contacts["optout@example.test"]["id"]
    assert app.record(app.prepare([demo]).json()["token"]).json() == {"recorded": 1}
    deleted = app.client.post(
        "/api/contacts/delete",
        headers=JSON,
        json={"ids": [demo, optout], "confirm": True},
    )
    assert deleted.json() == {"deleted": 2}
    app.import_rows(kind, [row(), row("optout@example.test")])
    contacts = app.contacts()
    assert contacts["demo@example.test"]["welcomed"] == 1
    assert contacts["optout@example.test"]["eligible"] == 0
    assert app.prepare([contacts["demo@example.test"]["id"]]).status_code == 400


@pytest.mark.parametrize("kind", ["xlsx", "csv"])
def test_contact_absent_from_a_later_file_is_untouched(app: App, kind: str) -> None:
    app.import_rows(kind, [row(), row("other@example.test")])
    before = app.contacts()["other@example.test"]
    app.import_rows(kind, [row()])
    assert app.contacts()["other@example.test"] == before
